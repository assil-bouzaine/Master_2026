"""Bundle CPU inputs and run v4/v5 on Kaggle (analysis plan v3 §3; docs/v5_runs.md §6).

    .venv/bin/python scripts/kaggle_cpu.py wheels     # once: pinned wheels -> private dataset
    .venv/bin/python scripts/kaggle_cpu.py push [--steps "lgbm_final pastas"] [--env KEY=VALUE]
    .venv/bin/python scripts/kaggle_cpu.py kernel     # push the staged kernel again, same bundle
    .venv/bin/python scripts/kaggle_cpu.py status | log
    .venv/bin/python scripts/kaggle_cpu.py pull       # -> results/v4/<run>, rescored

Kaggle without phone verification (Assil's account) runs kernels on CPU only and without
internet. Checked on 2026-10-24 with a probe kernel: Python 3.13, 4 CPUs, 32 GB RAM, no GPU,
no name resolution, pastas not installed and the other packages at other versions than
requirements.txt. Hence:
wheels: downloads the wheels of the pinned packages that the CPU baselines import (cp313,
  manylinux x86_64; `uvx pip download`, the venv has no pip) into results/_kaggle_cpu/wheels
  and uploads them as the private dataset <user>/pfe-wheels-cp313.
push: packs code, dataset v4, the daily SAFRAN files (Pastas), the cached feature panels and
  the configurations selected on v3 (scripts/v4_from_v3.py) into cpu_bundle.zip, with the
  cumulative pulled results as state.zip (resume), as the private dataset <user>/pfe-v4-cpu-bundle;
  waits until Kaggle has processed it; then pushes scripts/kaggle_cpu_run.py as the private
  kernel <user>/pfe-v4-cpu (CPU, internet off). Kaggle starts it at once and it runs
  without the laptop. The push then watches the start: on 2026-10-24 kernel version 3, pushed
  16 s after a new bundle version, ended in ERROR with an empty log and no output (it never
  ran; the same kernel pushed again 2 h later ran). `datasets status` answers "ready" for
  the dataset while its new version may still be processed, so a new version now gets
  VERSION_GRACE_S before the kernel is pushed, and a kernel that fails in its first minutes
  with an empty log is pushed once more.
kernel: pushes the kernel staged by the last push (results/_kaggle_cpu/kernel) again, when
  the bundle on Kaggle is still current; same start watch.
pull: validates the download before merging it into cumulative state and rotating the output.
  Copies finished runs (predictions.parquet present) to results/v4/<run> and rescores them with
  src.models.evaluate. Twin runs (world_*.json, src/models/twin.py) are copied as they are.
  Reports any failed steps after copying the results.
The bundle also carries the export tables of arms C and D (data/processed/kg/export_v4_*), which
the routed models and the twin read.
With --dataset v5, use pfe-v5-cpu-bundle, pfe-v5-cpu and pfe-wheels-cp313-v5.
The v5 wheel dataset includes CPU torch, PyG and Optuna with their dependencies.
Its local staging and resume files live under results/_kaggle_cpu/v5 so v4 stays frozen.
The bundle is shared with Colab CLI; v5 defaults to the input-only prepare_check step.
With --dataset v5c (docs/data_audit_2026-12-22.md), the v5 code reads the corrected dataset: the
files of data/processed/dataset_v5c and the panels of results/v5c/_cache take the v5 paths inside
the bundle, the resources are pfe-v5c-cpu-bundle and pfe-v5c-cpu (same wheels), and the pull goes
to results/v5c, so nothing of v5 is read back or overwritten.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from fnmatch import fnmatch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KAGGLE = str(Path(sys.executable).parent / "kaggle")
STAGE = ROOT / "results" / "_kaggle_cpu"              # results/ is gitignored
V4 = ROOT / "results" / "v4"
CPU_RESULTS = Path("results_cpu") / "v4"
BUNDLE, WHEELS, KERNEL = "pfe-v4-cpu-bundle", "pfe-wheels-cp313", "pfe-v4-cpu"
V5_BUNDLE, V5_WHEELS, V5_KERNEL = "pfe-v5-cpu-bundle", "pfe-wheels-cp313-v5", "pfe-v5-cpu"
V5C_BUNDLE, V5C_KERNEL = "pfe-v5c-cpu-bundle", "pfe-v5c-cpu"
VARIANTS = {"v5c": "v5"}   # corrected dataset -> the version whose code, paths and settings it uses
VERSION_GRACE_S = 120      # after "ready": time for Kaggle to unpack a new dataset version
WATCH_S, WATCH_STEP_S = 360, 30   # how long the start of a pushed kernel is watched
DEFAULT_STEPS = "naive lgbm lgbm_final lgbm_regimes pastas wellmodel"
EXPORT_POLICIES = ("main", "confident-only", "all-links")
EXPORT_REQUIRED_FILES = ("manifest.json", "edges_D.parquet", "nodes.parquet")
# The kernel and dispatcher control the interpreter, session, and result paths.
RUNNER_ENV = {"PY", "PYTHONPATH", "PYTHONIOENCODING", "PYTHONUNBUFFERED", "STEPS", "JOBS",
              "STATUS_FILE", "PFE_DATASET", "PFE_THREADS", "PFE_RESULTS", "BUDGET_H", "SYNC_S",
              "KAGGLE_INPUT", "KAGGLE_WORK", "PFE_CODE", "PIN_TARGET", "PFE_STATE"}
# The CPU baselines and routing imports, with their required dependencies.
# Versions come from requirements.txt.
PINNED = ["numpy", "pandas", "pyarrow", "scipy", "lightgbm", "narwhals", "pastas", "numba",
          "llvmlite", "matplotlib", "contourpy", "cycler", "fonttools", "kiwisolver", "pillow",
          "pyparsing", "packaging", "python-dateutil", "six", "pytz", "tzdata", "geopandas",
          "pyogrio", "shapely", "pyproj", "certifi", "charset-normalizer", "tqdm",
          "rdflib", "pyoxigraph", "requests", "idna", "urllib3"]
# PyG, Optuna and the CPU model imports, including their non-optional dependencies.
# Include py7zr for the crop-demand/RPG helper's deferred import as well.
PINNED_V5 = PINNED + [
    "torch", "torch_geometric", "optuna", "filelock", "typing-extensions", "setuptools",
    "sympy", "mpmath", "networkx", "jinja2", "markupsafe", "fsspec", "psutil", "xxhash",
    "aiohttp", "aiohappyeyeballs", "aiosignal", "attrs", "frozenlist", "multidict",
    "propcache", "yarl", "alembic", "colorlog", "mako", "sqlalchemy", "pyyaml",
    "py7zr", "texttable", "pycryptodomex", "brotli", "backports.zstd",
    "multivolumefile", "inflate64", "pyppmd", "pybcj",
]
PLATFORMS = ["manylinux2014_x86_64", "manylinux_2_17_x86_64", "manylinux_2_27_x86_64",
             "manylinux_2_28_x86_64", "manylinux_2_34_x86_64"]


def resources(dataset="v4"):
    """Keep each dataset's hosted resources and local resume files together."""
    if dataset == "v4":
        return STAGE, BUNDLE, WHEELS, KERNEL
    if dataset == "v5":
        return STAGE / "v5", V5_BUNDLE, V5_WHEELS, V5_KERNEL
    if dataset == "v5c":
        return STAGE / "v5c", V5C_BUNDLE, V5_WHEELS, V5C_KERNEL
    raise ValueError(f"Unsupported CPU dataset {dataset!r}")


def kg(*args, check=True):
    r = subprocess.run([KAGGLE, "-W", *args], capture_output=True, text=True)
    if check and r.returncode:
        sys.exit(f"kaggle {' '.join(args)} failed:\n{r.stdout}{r.stderr}")
    return r.stdout + r.stderr


def user():
    m = re.search(r"username:\s*(\S+)", kg("config", "view", check=False))
    if not m:
        sys.exit("no Kaggle username: log in first with .venv/bin/kaggle auth login")
    return m.group(1)


def upload(folder, slug):
    """folder -> private dataset <user>/<slug> (a new version if it exists); waits until ready."""
    u = user()
    (folder / "dataset-metadata.json").write_text(json.dumps(
        {"title": slug, "id": f"{u}/{slug}", "licenses": [{"name": "other"}]}, indent=1))
    new_version = "ready" in kg("datasets", "status", f"{u}/{slug}", check=False)
    if new_version:
        kg("datasets", "version", "-p", str(folder), "-m", time.strftime("%Y-%m-%d %H:%M"), "-t")
    else:
        kg("datasets", "create", "-p", str(folder), "-t")
    for _ in range(90):                                # Kaggle processes the upload first
        time.sleep(10)
        if "ready" in kg("datasets", "status", f"{u}/{slug}", check=False):
            if new_version:              # "ready" may still describe the previous version
                time.sleep(VERSION_GRACE_S)
            print(f"dataset {u}/{slug} ready")
            return
    sys.exit(f"dataset {slug} not ready after 15 min; run the command again later")


def download_wheels(dataset="v4"):
    """Download cp313 Linux wheels; check v5 cache pins and keep v4's count-based cache rule."""
    pins = dict(re.findall(r"^([A-Za-z0-9_.-]+)==([^\s#]+)", (ROOT / "requirements.txt")
                           .read_text(), flags=re.M))
    packages = PINNED_V5 if dataset == "v5" else PINNED
    wd = resources(dataset)[0] / "wheels"
    expected = {name.lower().replace("-", "_").replace(".", "_"): pins[name] for name in packages}

    def complete():
        files = list(wd.glob("*.whl"))
        if dataset == "v4":
            return len(files) == len(packages)
        parts = [p.name.split("-") for p in files]
        got = {name[0].lower(): name[1] for name in parts if len(name) >= 5}
        return len(files) == len(expected) and got == expected

    if not complete():
        shutil.rmtree(wd, ignore_errors=True)
        wd.mkdir(parents=True)
        plat = [a for p in PLATFORMS for a in ("--platform", p)]
        # The +cpu build is hosted on the PyTorch index, not PyPI. No CUDA wheels are needed.
        index = ["--extra-index-url", "https://download.pytorch.org/whl/cpu"] if dataset == "v5" else []
        subprocess.run(["uvx", "pip", "download", "-q", "--no-deps", "--only-binary=:all:",
                        "--python-version", "3.13", "--implementation", "cp", "--abi", "cp313",
                        *plat, *index, "-d", str(wd), *[f"{d}=={pins[d]}" for d in packages]], check=True)
    got = sorted(p.name for p in wd.glob("*.whl"))
    print(f"{len(got)} wheels, {sum(p.stat().st_size for p in wd.glob('*.whl')) / 1e6:.0f} MB")
    if not complete():
        sys.exit(f"expected {len(packages)} wheels with the required pins: {got}")
    return wd


def wheels(dataset="v4"):
    upload(download_wheels(dataset), resources(dataset)[2])


def bundle_state(stage, archive, dataset="v4", state_runs=None):
    """Pack the cumulative pulled results for resume, or the latest output before the first merge.

    state_runs: run-folder patterns to send (default: all). The new steps only need the runs they resume, and the
    pull merges into the local state, so a run left out here is not lost."""
    source = stage / "state"
    if not source.exists():
        source = stage / "output"
    runs = source / "results_cpu" / VARIANTS.get(dataset, dataset)
    if not runs.is_dir():
        return False
    files = [f for f in sorted(runs.rglob("*")) if f.is_file() and (
        state_runs is None or any(fnmatch(f.relative_to(runs).parts[0], p) for p in state_runs))]
    if not files and state_runs is not None:
        return False
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            z.write(f, f.relative_to(source))
    return True


def validate_export_overrides(overrides):
    """Check that each chosen folder has the export files needed for analysis plan §14 item 23."""
    folders = {}
    for policy, path in (overrides or {}).items():
        if policy not in EXPORT_POLICIES:
            sys.exit(f"Unknown export policy {policy!r}. Choose from {', '.join(EXPORT_POLICIES)}.")
        folder = Path(path).expanduser().resolve()
        missing = [name for name in EXPORT_REQUIRED_FILES if not (folder / name).is_file()]
        if missing:
            sys.exit(f"Export override for {policy} at {folder} is missing {', '.join(missing)}.")
        folders[policy] = folder
    return folders


def parse_export_overrides(assignments):
    """Turn repeatable POLICY=PATH options into the mapping used by the bundler."""
    overrides = {}
    for assignment in assignments:
        policy, separator, path = assignment.partition("=")
        if not separator or not policy or not path:
            sys.exit("--export-override expects POLICY=PATH")
        overrides[policy] = path
    return validate_export_overrides(overrides)


def bundle(stage=None, slim=False, export_override=None, dataset="v4", state_runs=None):
    """Build the shared Kaggle/Colab CPU archive (analysis plan v3 §3 and R4)."""
    if dataset not in ("v4", "v5", "v5c"):
        sys.exit(f"Unsupported CPU dataset {dataset!r}. Choose v4, v5 or v5c.")
    variant, dataset = dataset, VARIANTS.get(dataset, dataset)
    if dataset == "v5" and export_override:
        sys.exit("Export overrides are not supported for dataset v5 yet.")
    if stage is None:
        stage = resources(variant)[0]
    overrides = validate_export_overrides(export_override)
    ds = stage / "dataset"
    target = ds.resolve()
    for policy, folder in overrides.items():
        if folder.is_relative_to(target) or target.is_relative_to(folder):
            sys.exit(f"Export override for {policy} at {folder} overlaps the bundle staging folder {target}.")
    sys.path.insert(0, str(ROOT))
    from src.config import INTERIM, PROCESSED, RAW
    export_root = PROCESSED / "kg"
    export_prefix = f"export_{dataset}_"
    exports = sorted(path for path in export_root.glob(f"{export_prefix}*")
                     if path.name.removeprefix(export_prefix) not in overrides)
    cropcal = INTERIM / f"pumping_weekly_cropcal_{variant}.parquet"
    routing_inputs = [RAW / "safran" / "grid_cells_66.parquet", cropcal]
    if variant != dataset and not cropcal.is_file():
        print(f"Note: no {cropcal.name}: a fit with the crop-calendar pumping (reconstruction 3) will stop on Kaggle, it never falls back on {dataset}'s table.")
        routing_inputs.remove(cropcal)
    for path in routing_inputs:
        if not path.is_file():
            raise FileNotFoundError(f"required routing input is missing: {path}")
    # v5: the daily SAFRAN files (≈ 15 MB, 1990–) always, because the Pastas reference (step pastas_trainobs) reads
    # them; v4 keeps its rule (left out of slim bundles).
    daily = ([] if slim and dataset == "v4"
             else sorted((RAW / "safran").glob("sim2_66_[0-9]*.parquet")))
    results = V4 if dataset == "v4" else ROOT / "results" / dataset
    data, cache = PROCESSED / f"dataset_{variant}", ROOT / "results" / variant / "_cache"
    if variant != dataset and not data.is_dir():
        sys.exit(f"{data} is missing (python -m src.dataset.corrected)")
    # a variant's files take the paths of the version whose code reads them
    renamed = {} if variant == dataset else {data: PROCESSED / f"dataset_{dataset}", cache: results / "_cache",
                                             cropcal: INTERIM / f"pumping_weekly_cropcal_{dataset}.parquet"}
    panels = sorted(p for p in cache.glob("panel*.parquet")
                    if not slim or not p.match("panel_lu_*.parquet"))
    # scripts/p4_queue.py: the Phase 4 queue that the p4_queue step of run_v4_cpu.sh calls; v5 also packs
    # scripts/replay_check_v5.py, which the replay_check step runs (2026-12-14: the step failed with "No module named
    # scripts.replay_check_v5" on Colab because the bundle did not carry it)
    include = [ROOT / "src", ROOT / "scripts" / f"run_{dataset}_cpu.sh", ROOT / "scripts" / "p4_queue.py",
               *([ROOT / "scripts" / "replay_check_v5.py"] if dataset == "v5" else []),
               ROOT / "requirements.txt",
               ROOT / "tests" / "__init__.py", ROOT / "tests" / "test_ealstm.py",
               data, *daily,
               *routing_inputs, *exports,
               *panels,
               *sorted(cache.glob("panel*.json"))]  # land-use identity records
    if dataset == "v4":
        include.extend([*sorted(V4.glob("*_tuning/best.json")), *sorted(V4.glob("*_tuned/best.json"))])
    else:
        # v5: the Hybrid-GNN v2 settings of src.models.tune_hgnn (read by the R4 blocks and the twin v2), the frozen
        # legacy selections staged by scripts/v5_from_v4.py (the CPU baselines' lgbm_noclim_tuned among them), and the
        # contrast configuration that the remote step p5_M4_select reads (src/analysis/rq2_soft_select.py).
        include.extend([*sorted(results.glob("*_tuning/best.json")), *sorted(results.glob("*_tuned/best.json")),
                        ROOT / "configs" / "phase5_contrasts.json"])
    shutil.rmtree(ds, ignore_errors=True)
    ds.mkdir(parents=True)
    with zipfile.ZipFile(ds / "cpu_bundle.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for item in include:
            files = [item] if item.is_file() else sorted(p for p in item.rglob("*") if p.is_file())
            for f in files:
                if "__pycache__" not in f.parts:
                    target_path = next((new / f.relative_to(old) for old, new in renamed.items()
                                        if f.is_relative_to(old)), f)
                    z.write(f, target_path.relative_to(ROOT))
        for policy, folder in overrides.items():
            print(f"Export override for {policy}: {folder}")
            files = sorted(path.relative_to(folder) for path in folder.rglob("*") if path.is_file())
            if not any(len(path.parts) > 1 and path.parts[0] == "controls" for path in files):
                print(f"Warning: export override for {policy} has no controls/ files.")
            destination = export_root.relative_to(ROOT) / f"{export_prefix}{policy}"
            for path in files:
                z.write(folder / path, destination / path)
    with_state = bundle_state(stage, ds / "state.zip", dataset=variant,
                              **({} if state_runs is None else {"state_runs": state_runs}))
    print(f"cpu_bundle.zip: {(ds / 'cpu_bundle.zip').stat().st_size / 1e6:.1f} MB"
          + (", with state.zip" if with_state else ""))
    return ds


def parse_env(assignments):
    """Validate shell environment overrides before contacting Kaggle."""
    env = {}
    for assignment in assignments:
        key, separator, value = assignment.partition("=")
        if not separator or not re.fullmatch(r"[A-Z][A-Z0-9_]*", key):
            sys.exit("--env expects KEY=VALUE with a name matching [A-Z][A-Z0-9_]*")
        if key in RUNNER_ENV:
            sys.exit(f"--env cannot override {key}: the runner controls it")
        env[key] = value
    return env


def push(steps, budget, env_assignments=(), export_override=None, dataset="v4", state_runs=None):
    env = parse_env(env_assignments)
    if dataset != "v4" and export_override:
        sys.exit("Export overrides are not supported for dataset v5 yet.")
    stage, bundle_slug, wheel_slug, kernel_slug = resources(dataset)
    if env:
        print(f"kernel environment overrides: {json.dumps(env)}")
    u = user()
    if "ready" not in kg("datasets", "status", f"{u}/{wheel_slug}", check=False):
        sys.exit(f"dataset {u}/{wheel_slug} missing: run `scripts/kaggle_cpu.py wheels --dataset {dataset}` first")
    selected = {"dataset": dataset} if dataset != "v4" else {}
    limited = {} if state_runs is None else {"state_runs": state_runs}
    upload(bundle(stage=stage, export_override=export_override, **selected, **limited), bundle_slug)
    kd = stage / "kernel"
    shutil.rmtree(kd, ignore_errors=True)
    kd.mkdir(parents=True)
    code = (ROOT / "scripts" / "kaggle_cpu_run.py").read_text()
    code = re.sub(r'"STEPS", ".*?"', f'"STEPS", "{steps}"', code, count=1)
    code = re.sub(r'"BUDGET_H", [\d.]+', f'"BUDGET_H", {budget}', code, count=1)
    code = code.replace("\nKERNEL_ENV = {}\n", f"\nKERNEL_ENV = {env!r}\n", 1)
    if VARIANTS.get(dataset, dataset) == "v5":
        code = code.replace('DATASET = os.environ.get("PFE_DATASET", "v4")',
                            'DATASET = os.environ.get("PFE_DATASET", "v5")', 1)
    (kd / "kaggle_cpu_run.py").write_text(code)
    (kd / "kernel-metadata.json").write_text(json.dumps(
        {"id": f"{u}/{kernel_slug}", "title": kernel_slug, "code_file": "kaggle_cpu_run.py",
         "language": "python", "kernel_type": "script", "is_private": True,
         "enable_gpu": False, "enable_tpu": False, "enable_internet": False,
         "dataset_sources": [f"{u}/{bundle_slug}", f"{u}/{wheel_slug}"],
         "competition_sources": [], "kernel_sources": [], "model_sources": []}, indent=1))
    push_kernel(**selected)


def push_kernel(retry=True, dataset="v4"):
    """Push the staged kernel and watch its start; one more push if it dies at once, silently."""
    stage, _, _, kernel_slug = resources(dataset)
    kd = stage / "kernel"
    if not (kd / "kernel-metadata.json").exists():
        sys.exit("no staged kernel: run `scripts/kaggle_cpu.py push` first")
    print(kg("kernels", "push", "-p", str(kd)).strip())
    ref = f"{user()}/{kernel_slug}"
    for waited in range(0, WATCH_S, WATCH_STEP_S):
        time.sleep(WATCH_STEP_S)
        status = kg("kernels", "status", ref, check=False).lower()
        if "error" in status or "cancel" in status:
            log = kg("kernels", "logs", ref, check=False).strip()
            if len(log) > 10:            # it ran and stopped: show why, do not retry blindly
                sys.exit(f"kernel failed after {waited + WATCH_STEP_S} s; log tail:\n{log[-2000:]}")
            if retry:
                print(f"kernel ended in ERROR with an empty log after {waited + WATCH_STEP_S} s "
                      "(it did not start): pushing it once more")
                return push_kernel(retry=False, dataset=dataset)
            sys.exit("the kernel did not start twice: check https://www.kaggle.com/code/" + ref)
        if "complete" in status:
            print("kernel already complete: `scripts/kaggle_cpu.py pull`")
            return
    print(f"kernel running after {WATCH_S} s: it continues without the laptop "
          "(`scripts/kaggle_cpu.py status`, then `pull`)")


def fetch_pages(destination, pages, get, workers=16):
    """Write every file of every page under `destination`, `workers` downloads at a time.

    `pages` yields lists of (file name, url); `get(url)` returns the file's bytes. The Kaggle CLI downloads a
    kernel's output one file at a time, and each file costs about 5 s of latency whatever its size (measured
    2026-12-14: 69 files in 16 minutes for an R4 output of well over a thousand files), so the files of a page
    are fetched in parallel, right after the page is listed (its URLs are signed and expire). A name that
    would land outside `destination` is refused. Returns (files, bytes)."""
    from concurrent.futures import ThreadPoolExecutor
    destination = Path(destination).resolve()

    def fetch(entry):
        name, url = entry
        out = (destination / name).resolve()
        if destination not in out.parents:
            raise ValueError(f"output file {name!r} would land outside {destination}")
        for attempt in range(1, 5):
            try:
                content = get(url)
                break
            except Exception:
                if attempt == 4:
                    raise
                time.sleep(5 * attempt)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(content)
        return len(content)

    files = size = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for page in pages:
            size += sum(pool.map(fetch, page))
            files += len(page)
            print(f"downloaded {files} files ({size / 1e6:.1f} MB)", flush=True)
    return files, size


def kernel_output_pages(owner, kernel_slug, page_size=200):
    """Yield the (file name, signed url) pairs of a kernel's output, one listing page at a time."""
    from kaggle.api.kaggle_api_extended import KaggleApi
    from kagglesdk.kernels.types.kernels_api_service import ApiListKernelSessionOutputRequest
    api = KaggleApi()
    api.authenticate()
    token = None
    with api.build_kaggle_client() as client:
        while True:
            request = ApiListKernelSessionOutputRequest()
            request.user_name, request.kernel_slug, request.page_size = owner, kernel_slug, page_size
            if token:
                request.page_token = token
            response = client.kernels.kernels_api_client.list_kernel_session_output(request)
            yield [(item.file_name, item.url) for item in (response.files or [])]
            token = response.next_page_token
            if not token:
                return


def http_get(url):
    import requests
    response = requests.get(url, timeout=300)
    response.raise_for_status()
    return response.content


def download_output(destination, dataset="v4"):
    u = user()
    kernel_slug = resources(dataset)[3]
    status = kg("kernels", "status", f"{u}/{kernel_slug}")
    print(status.strip())
    if "running" in status.lower() or "queued" in status.lower():
        sys.exit("still running: pull when it has finished")
    fetch_pages(destination, kernel_output_pages(u, kernel_slug), http_get)


def pull(stage=None, results=V4, download=None, dataset="v4"):
    """Merge CPU results for the selected dataset and score finished runs only."""
    variant, dataset = dataset, VARIANTS.get(dataset, dataset)
    cpu_results = Path("results_cpu") / dataset
    if stage is None:
        stage = resources(variant)[0]
    if variant != "v4" and results == V4:
        results = ROOT / "results" / variant
    incoming = stage / "output_incoming"
    output = stage / "output"
    previous = stage / "output_prev"
    state = stage / "state" / cpu_results
    if incoming.exists():
        shutil.rmtree(incoming)
    incoming.mkdir(parents=True)
    if download is None:
        download = download_output if variant == "v4" else lambda dst: download_output(dst, dataset=variant)
    download(incoming)
    if not (incoming / "run_kaggle_cpu.log").is_file():
        sys.exit(f"download is missing {incoming / 'run_kaggle_cpu.log'}")

    if not state.exists() and (output / cpu_results).is_dir():
        shutil.copytree(output / cpu_results, state)
    if (incoming / cpu_results).is_dir():
        shutil.copytree(incoming / cpu_results, state, dirs_exist_ok=True)
    if previous.exists():
        shutil.rmtree(previous)
    if output.exists():
        output.rename(previous)
    incoming.rename(output)

    runs, twins, studies = [], [], []
    for d in sorted((output / cpu_results).glob("*")):
        if (d / "predictions.parquet").exists():
            shutil.copytree(d, results / d.name, dirs_exist_ok=True)
            runs.append(d.name)
        elif any(d.glob("*/world_*.json")):          # twin runs (src/models/twin.py): no rescoring
            shutil.copytree(d, results / d.name, dirs_exist_ok=True)
            twins.append(f"{d.name} ({len(list(d.glob('*/world_*.json')))} worlds)")
        elif d.name.endswith("_tuning") and any((d / f).exists() for f in ("study.db", "best.json")):
            # Tuning studies (src/models/tune_hgnn.py and the like): the same rule as the GPU
            # importer (scripts/colab_pull.py). Nothing to score; the twin and the arms read best.json.
            shutil.copytree(d, results / d.name, dirs_exist_ok=True)
            studies.append(d.name)
        elif dataset == "v5" and d.name in ("_smoke", "_diag") and d.is_dir():
            # PFE_NO_SCORE leaves checkpoints only, and diagnostics (src.models.hgnn_diag) write records
            # only: keep them without invoking evaluation.
            shutil.copytree(d, results / d.name, dirs_exist_ok=True)
            print("smoke checkpoints copied:" if d.name == "_smoke" else "diagnostics copied:", d.name)
        elif dataset == "v5" and d.is_dir() and (d.name.startswith("p5_") or d.name == "_p4_logs"):
            # Keep unfinished seeds and LWO folds too, so a budget stop loses no R4 work.
            shutil.copytree(d, results / d.name, dirs_exist_ok=True)
            print("R4 work copied:", d.name)
    print("finished runs copied:", " ".join(runs) or "none")
    if twins:
        print("twin runs copied:", ", ".join(twins))
    if studies:
        print("tuning folders copied:", " ".join(studies))
    if runs:
        subprocess.run([sys.executable, "-m", "src.models.evaluate", *runs], cwd=ROOT,
                       env={**os.environ, "PFE_DATASET": dataset, "PFE_RESULTS": str(results.resolve())}
                       | ({} if variant == dataset else {"PFE_DATASET_DIR": f"data/processed/dataset_{variant}"}),
                       check=True)
    log = output / "run_kaggle_cpu.log"
    print("".join(log.read_text().splitlines(keepends=True)[-15:]))
    status_file = output / "run_status.json"
    if status_file.is_file():
        status = json.loads(status_file.read_text())
        print(json.dumps(status, indent=2))
        if status["failed_steps"] or (status["exit"] != 0 and not status["budget_stop"]):
            sys.exit(1)
        if status["budget_stop"]:
            print("time budget used: push again to continue")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["wheels", "push", "kernel", "status", "log", "pull"])
    ap.add_argument("--steps", default=None, help="dispatcher steps (v4: baselines; v5: prepare_check)")
    ap.add_argument("--budget", type=float, default=11.0, help="hours before a clean stop")
    ap.add_argument("--env", action="append", default=[], metavar="KEY=VALUE",
                    help="override a dispatcher environment setting on push (repeatable)")
    ap.add_argument("--export-override", action="append", default=[], metavar="POLICY=PATH",
                    help="bundle a chosen graph export folder on push (repeatable)")
    ap.add_argument("--dataset", choices=("v4", "v5", "v5c"), default="v4")
    ap.add_argument("--state-runs", nargs="*", default=None, metavar="PATTERN",
                    help="on push, send only these earlier runs for resume (default: all; none given: none)")
    a = ap.parse_args(argv)
    if a.env and a.action != "push":
        ap.error("--env is only supported by push")
    if a.export_override and a.action != "push":
        ap.error("--export-override is only supported by push")
    if a.state_runs is not None and a.action != "push":
        ap.error("--state-runs is only supported by push")
    selected = {"dataset": a.dataset} if a.dataset != "v4" else {}
    steps = a.steps if a.steps is not None else "prepare_check" if a.dataset == "v5" else DEFAULT_STEPS
    if a.action == "wheels":
        wheels(**selected)
    elif a.action == "push":
        push(steps, a.budget, a.env, parse_export_overrides(a.export_override), **selected,
             **({} if a.state_runs is None else {"state_runs": a.state_runs}))
    elif a.action == "kernel":
        push_kernel(**selected)
    elif a.action == "pull":
        pull(**selected)
    else:
        print(kg("kernels", "status" if a.action == "status" else "logs",
                 f"{user()}/{resources(a.dataset)[3]}"))


if __name__ == "__main__":
    main()
