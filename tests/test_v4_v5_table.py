"""Check the descriptive R4.4 comparison with small, independent saved tables.

Temporary roots keep the tests separate from remote runs and real results.
No dataset, predictions, fitted model or statistical test is needed.

    PFE_DATASET=v5 python -m tests.test_v4_v5_table
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import time

import pandas as pd

from src.analysis import v4_v5_table as report


def write_summary(root, run, nse, weeks):
    """Use different values for each split and group to expose wrong selections."""
    rows = []
    for split_index, split in enumerate(("validation", "test_drought", "test_recovery")):
        for group_index, group in enumerate(("all core", "Pliocene multilayer", "recent alluvium",
                                           "ancient alluvium", "Corbières karst", "other")):
            offset = split_index * 0.01 + group_index * 0.001
            rows.append({"task": "simulation", "horizon": 0, "split": split, "variant": "all",
                         "n_wells": 10 - group_index, "n_weeks": weeks + split_index + group_index,
                         "NSE": nse + offset, "KGE": nse + offset + 0.1,
                         "RMSE": 1.5 - nse - offset, "bias": 0, "r": 0.8, "alpha": 0.9,
                         "beta_n": 0, "skill": nse + offset + 0.05, "group": group})
    # These share a split/group with a wanted row but must never reach the report.
    for task, variant in (("forecast", "all"), ("simulation", "all_unmasked"),
                          ("simulation", "strict")):
        rows.append(dict(rows[0], task=task, variant=variant, NSE=99.0))
    rows.append(dict(rows[0], group="plain core", NSE=99.0))
    folder = root / run
    folder.mkdir(parents=True)
    path = folder / "metrics_summary.csv"
    pd.DataFrame(rows).to_csv(path, index=False)
    return path


def table_row(section, arm, group):
    prefix = f"| {arm} | {group} | "
    line = next(line for line in section.splitlines() if line.startswith(prefix))
    return line.strip("|").strip().split(" | ")


def fixture(base):
    v4, v5 = base / "v4", base / "v5"
    for suffix in ("", "_lwo"):
        for run in ("p4_B1_A_r1", "p4_B1_B_r1", "p4_B2_C_r1", "p4_B2_D_r1"):
            write_summary(v4, run + suffix, 0.2, 100)
    for run, nse, weeks in (("p5_M1_A_r1", 0.6, 120), ("p5_M1_A_r1_lwo", 0.5, 130),
                            ("p5_M2_D_r1", 0.65, 140), ("p5_L1_r1", 0.35, 150)):
        write_summary(v5, run, nse, weeks)
    (v5 / "p5_M1_B_r1").mkdir()  # Folder exists, but scoring has not finished.
    return v4, v5


def test_values_and_pending():
    with TemporaryDirectory() as tmp:
        base = Path(tmp)
        v4, v5 = fixture(base)
        output = base / "docs" / "comparison.md"
        assert report.main(output, v4, v5) == output
        markdown = output.read_text(encoding="utf-8")
        r1 = markdown.split("## R1 (reconstruction 1)", 1)[1].split("## R2", 1)[0]
        validation, drought, recovery = (r1.split(f"### {name}", 1)[1].split("### ", 1)[0]
                                         for name in ("Validation", "Drought", "Recovery"))
        assert table_row(validation, "A", "all core") == [
            "A", "all core", "0.200", "0.600", "0.400", "0.250", "0.650",
            "0.300", "0.700", "1.300", "0.900", "10", "10", "100", "120"]
        assert table_row(drought, "A", "Pliocene multilayer") == [
            "A", "Pliocene multilayer", "0.211", "0.611", "0.400", "0.261", "0.661",
            "0.311", "0.711", "1.289", "0.889", "9", "9", "102", "122"]
        assert table_row(recovery, "A", "other")[2:5] == ["0.225", "0.625", "0.400"]
        assert table_row(validation, "B", "all core")[2:5] == ["0.200", "—", "—"]
        assert table_row(validation, "C", "all core")[2:5] == ["0.200", "—", "—"]
        assert "99.000" not in markdown and "| plain core |" not in markdown
        assert len([line for line in validation.splitlines() if line.startswith("| A |")]) == 6
        pending = markdown.split("## Pending pairs and rows", 1)[1]
        assert "v5 `p5_M1_B_r1`: no metrics_summary.csv yet" in pending
        assert "v5 `p5_M2_C_r1`: run missing" in pending
        assert report.EXPLORATORY in drought
        assert "v4 n_weeks | v5 n_weeks" in validation
        for text in ("2026-11-25", "2026-11-22", "2026-10-04", "not paired",
                     "scored well-weeks", "no p-value", "datum-free"):
            assert text in markdown
        assert "Read 12/17 run summaries" in markdown
    print("  1. Exact group medians, Δ NSE, counts, selection, labels and two pending reasons pass.")


def test_r2_and_ladder():
    with TemporaryDirectory() as tmp:
        base = Path(tmp)
        v4, v5 = fixture(base)
        output = report.main(base / "comparison.md", v4, v5)
        markdown = output.read_text(encoding="utf-8")
        r2 = markdown.split("## R2", 1)[1].split("## Ladder", 1)[0]
        assert table_row(r2, "A", "all core")[2:5] == ["0.200", "0.500", "0.300"]
        for arm in ("B", "C", "D"):
            assert f"| {arm} |" not in r2
        assert report.EXPLORATORY in r2.split("### Drought", 1)[1].split("### Recovery", 1)[0]
        ladder = markdown.split("## Ladder", 1)[1].split("## Pending", 1)[0]
        data_change, model_change = ladder.split("### Model change", 1)
        assert table_row(data_change, "Data change", "all core")[2:5] == ["0.200", "0.350", "0.150"]
        assert table_row(model_change, "Model change", "all core")[2:5] == ["0.350", "0.650", "0.300"]
        assert "v4 D n_weeks | v5 L1 n_weeks" in data_change
        assert "v5 L1 n_weeks | v5 D n_weeks" in model_change
        assert ladder.count(report.EXPLORATORY) == 2
        assert "Kaggle" in ladder and "Colab" in ladder and "descriptive" in ladder

        # A partially scored R2 run must not create a comparison without both rows.
        path = v5 / "p5_M1_A_r1_lwo" / "metrics_summary.csv"
        table = pd.read_csv(path)
        table = table.loc[~(table["split"].eq("test_drought") & table["group"].eq("other"))]
        table.to_csv(path, index=False)
        report.main(output, v4, v5)
        markdown = output.read_text(encoding="utf-8")
        drought = markdown.split("## R2", 1)[1].split("### Drought", 1)[1].split("### Recovery", 1)[0]
        assert "| A | other |" not in drought
        assert "missing rows test_drought/other" in markdown
    print("  2. R2 needs both rows; ladder subtracts the correct data/model medians; absent rows are pending.")


def test_no_v5_and_undefined_metric():
    with TemporaryDirectory() as tmp:
        base = Path(tmp)
        v4, v5 = base / "v4", base / "v5"
        path = write_summary(v4, "p4_B2_D_r1", -0.2, 100)
        table = pd.read_csv(path)
        table.loc[0, "KGE"] = float("nan")
        table.to_csv(path, index=False)
        output = report.main(base / "comparison.md", v4, v5)
        markdown = output.read_text(encoding="utf-8")
        assert table_row(markdown, "D", "all core")[2:10] == [
            "-0.200", "—", "—", "-0.150", "—", "—", "—", "1.700"]
        assert "Read 1/17 run summaries; 10 pairs have missing runs or requested rows." in markdown
        assert "No rows with both sides available yet." in markdown
        assert "`p5_L1_r1`: run missing" in markdown
        # A completely empty results tree is also a normal pending report.
        report.main(output, base / "empty_v4", v5)
        assert "Read 0/17 run summaries" in output.read_text(encoding="utf-8")
    print("  3. No v5 runs, missing v4, negative NSE and undefined KGE produce an honest pending report.")


if __name__ == "__main__":
    started = time.perf_counter()
    test_values_and_pending()
    test_r2_and_ladder()
    test_no_v5_and_undefined_metric()
    print(f"test_v4_v5_table: all checks passed ({time.perf_counter() - started:.2f}s)")
