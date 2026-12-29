"""Check the paper's twin figure and numbers against the saved scores and the committed report (docs/results_twin_v5.md).

    python -m tests.test_fig_twin_v2

1. Every number of twin_v2_numbers.tex is recomputed from the world files, without pandas and without the tool's own functions.
2. The main case agrees with the report that Gate R3 was read on: counts, medians and the sign test.
3. The figure and the numbers rebuild byte for byte; an aquifer that is missing stops the tool.
"""
import json
import re
from math import exp
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from unittest.mock import patch

from paper.tools import fig_twin_v2 as F

ROOT = Path(__file__).resolve().parents[1]


def scores(folder):
    return [json.loads(f.read_text(encoding="utf-8"))["scores"] for f in (ROOT / "results/v5" / folder).glob("world_*.json")]


def commands(text):
    got = dict(re.findall(r"\\newcommand\{\\([A-Za-z]+)\}\{\\num\{([^{}]+)\}\}", text))
    assert len(got) == text.count(r"\newcommand")
    return got


def test_numbers(got):
    want = {}
    for folder, n, _, key in F.CASES:
        s = scores(folder)
        want[f"{key}Worlds"] = len(s)
        want[f"{key}PumpingBetter"] = sum(x["pumping_error_D"] < x["pumping_error_C"] for x in s)
        want[f"{key}LevelBetter"] = sum(x["log_rmse_D_over_C"] < 0 for x in s)
        for a in "CDT":
            want[f"{key}PumpingError{a}"] = f"{median(x[f'pumping_error_{a}'] for x in s):.2f}"
        want[f"{key}PumpingPercent"] = f"{100 * (median(x['pumping_error_D'] / x['pumping_error_C'] for x in s) - 1):.0f}"
        want[f"{key}LevelPercent"] = f"{100 * (median(exp(x['log_rmse_D_over_C']) for x in s) - 1):.0f}"
    main = scores(F.CASES[0][0])
    for a in "CDT":
        want[f"MainCutError{a}"] = f"{median(x[f'intervention_well_rel_error_{a}'] for x in main):.2f}"
    want["SignP"] = f"{0.5 ** 30:.1e}"  # all 30 of 30
    assert got == {f"twinTwo{k}": str(v) for k, v in want.items()}, {k: (got.get(f"twinTwo{k}"), v) for k, v in want.items() if got.get(f"twinTwo{k}") != str(v)}
    print(f"  1. {len(got)} numbers recomputed from {sum(n for _, n, _, _ in F.CASES)} saved aquifers")


def test_report(got):
    line = next(x for x in (ROOT / "docs/results_twin_v5.md").read_text(encoding="utf-8").splitlines() if x.startswith("| twin_v2 | tuned |"))
    cells = [c.strip() for c in line.strip("|").split("|")]
    assert (cells[2], cells[3], cells[4]) == ("30", got["twinTwoMainPumpingBetter"], "0") and cells[-1] == "PASS"
    for a, cell in zip("CDT", cells[7:10]):
        assert abs(float(cell.split()[0]) - float(got[f"twinTwoMainPumpingError{a}"])) <= 0.0051, (a, cell)
    print("  2. the main case is the one of the report: 30 of 30, same errors")


def test_rebuild():
    with TemporaryDirectory() as d:
        a, b = Path(d) / "a", Path(d) / "b"
        for out in (a, b):
            F.main(["--out", str(out), "--tables-out", str(out)])
        assert {p.name for p in a.iterdir()} == {"twin_v2.pdf", "twin_v2.png", "twin_v2_numbers.tex"}
        for p in a.iterdir():
            assert p.read_bytes() == (b / p.name).read_bytes(), p.name
        got = commands((a / "twin_v2_numbers.tex").read_text(encoding="utf-8"))
    with patch.object(F, "CASES", ((F.CASES[0][0], 31, *F.CASES[0][2:]),)):
        try:
            F.worlds()
        except ValueError as error:
            assert "expected 31" in str(error)
        else:
            raise AssertionError("a missing aquifer must stop the tool")
    print("  3. rebuilds byte for byte; a missing aquifer stops it")
    return got


if __name__ == "__main__":
    numbers = test_rebuild()
    test_numbers(numbers)
    test_report(numbers)
    print("test_fig_twin_v2: all checks passed")
