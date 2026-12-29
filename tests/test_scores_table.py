"""Check the paper's table of scores against the committed reports.

    python -m tests.test_scores_table

1. Every printed number is the one of its report: the baselines' to the digit, the hybrid's within its rounding (docs/results_final_arms_v5c.md prints three decimals).
2. Models fitted before the correction of the data are marked, and only those; the final model is the one the freeze names.
3. Table and numbers agree; the files rebuild byte for byte; a model missing from its report stops the tool.
"""
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from paper.tools import scores_table as S

DOCS = Path(__file__).resolve().parents[1] / "docs"
COLUMNS = ("ValidationNSE", "DroughtNSE", "DroughtSkill", "RecoveryNSE", "RecoverySkill")


def main_rows(path):
    """Column positions are written out here: model, validation NSE, drought NSE and skill, recovery NSE and skill."""
    got = {}
    for line in (DOCS / path).read_text(encoding="utf-8").splitlines():
        c = [x.strip() for x in line.strip().strip("|").split("|")]
        if c[:2] == ["simulation", "0"] and len(c) == 14:
            got[c[2]] = tuple(float(c[i]) for i in (3, 5, 7, 6, 8))
    return got


def test_numbers(rows):
    reports = {"v5c": main_rows("results_baselines_v5c.md"), "v5": main_rows("results_baselines_v5.md")}
    hybrid = {}
    for line in (DOCS / "results_final_arms_v5c.md").read_text(encoding="utf-8").splitlines():
        c = [x.strip() for x in line.strip().strip("|").split("|")]
        if len(c) == 9 and c[1] == "R1" and c[0] in ("A", "B", "C", "D", "none"):
            hybrid[c[0], c[2]] = tuple(float(x) for x in c[3:])
    seen = 0
    for _, entries in S.GROUPS:
        for _, source, name, key in entries:
            r = next(x for x in rows if x["key"] == key)
            if source == "arms":
                run = name if name in hybrid else (name[0], "v5c")          # A and B were not refitted with land cover: one row in the report
                want = tuple(hybrid[run][i] for i in (0, 2, 3, 4, 5))
                assert all(abs(r[k] - w) <= 6e-4 for k, w in zip(COLUMNS, want)), (key, want)
            else:
                assert tuple(r[k] for k in COLUMNS) == reports[source][name], key
            seen += len(COLUMNS)
    print(f"  1. {seen} numbers equal the reports")


def test_marks(rows):
    text = S.table(rows)
    assert {r["key"] for r in rows if r["data"] == "v5"} == {"DistanceGNN", "Taccari", "BlackBoxC", "BlackBoxD"} and text.count(" & before & ") == 4
    final = [line for line in text.splitlines() if "(final)" in line]
    assert len(final) == 1 and final[0].startswith(r"\textbf{D: facts, knowledge graph, land cover (final)} & corrected")
    printed = [re.findall(r"\\num\{([^{}]+)\}", line) for line in text.splitlines() if r"\num{" in line]
    commands = dict(re.findall(r"\\newcommand\{\\score([A-Za-z]+)\}\{\\num\{([^{}]+)\}\}", S.numbers(rows)))
    assert len(commands) == len(rows) * 5 and printed == [[commands[r["key"] + k] for k in COLUMNS] for r in rows]
    assert text.count(r"\begin{") == text.count(r"\end{") and text.count("{") == text.count("}")
    print("  2. the four models fitted before the correction are marked; table = commands")


def test_rebuild():
    with TemporaryDirectory() as d:
        for name in ("a", "b"):
            S.main(["--out", str(Path(d) / name)])
        assert all((Path(d) / "a" / f).read_bytes() == (Path(d) / "b" / f).read_bytes() for f in ("scores.tex", "scores_numbers.tex"))
    with patch.object(S, "GROUPS", (("x", (("Unknown", "v5c", "No such model", "Unknown"),)),)):
        try:
            S.read()
        except KeyError as error:
            assert "No such model" in str(error)
        else:
            raise AssertionError("a missing model must stop the tool")
    print("  3. rebuilds byte for byte; a missing model stops it")


if __name__ == "__main__":
    data = S.read()
    test_numbers(data)
    test_marks(data)
    test_rebuild()
    print("test_scores_table: all checks passed")
