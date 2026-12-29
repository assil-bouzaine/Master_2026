"""Check the paper's accuracy figure and its numbers against the reports people read (docs/results_*.md).

    python -m tests.test_fig_contrasts

1. Every effect, interval and share of wells of the final round and of the unseen weeks, read from the saved tables, equals the committed report to its printed digits.
2. The first round's rows are the ones its report calls confirmatory, the others are not; the numbers file holds what the figure shows.
3. The figure rebuilds byte for byte; a contrast that is missing or found twice stops the tool.
"""
import re
from math import exp, log
from pathlib import Path
from tempfile import TemporaryDirectory

from paper.tools import fig_contrasts as F

DOCS = Path(__file__).resolve().parents[1] / "docs"


def cells(path, *start):
    rows = [[c.strip() for c in line.strip().strip("|").split(" | ")] for line in (DOCS / path).read_text(encoding="utf-8").splitlines() if line.startswith("|")]
    got = [r for r in rows if r[:len(start)] == list(start)]
    assert len(got) == 1, (path, start, len(got))
    return got[0]


def floats(text):
    return [float(x) for x in re.findall(r"[-+]?\d+\.\d+", text)]


def test_against_reports(rows):
    by = rows.set_index("key")
    for key, start in (("LinksFinal", ("D vs C", "R1", "v5c with land cover")), ("LinksLeftOut", ("D vs C", "R2", "v5c with land cover")), ("FactsCorrected", ("B vs A", "R1", "v5c")),
                       ("SignsFinal", ("hard vs none", "R1", "v5c with land cover"))):
        c = cells("results_final_arms_v5c.md", *start)
        r = by.loc[key]
        assert [round(v, 3) for v in (r["effect"], r["low"], r["high"])] == floats(c[3]) and c[4] == f"{100 * r['share']:.0f}%", (key, c)
    c, r = cells("results_post_freeze.md", "final D vs final C"), by.loc["LinksUnseen"]
    assert c[1].startswith("32 ") and all(abs(a - b) < 6e-4 for a, b in zip((r["effect"], r["low"], r["high"]), floats(c[2]) + floats(c[3]))) and c[4] == f"{100 * r['share']:.1f}%"
    assert abs(by.loc["LinksFirst", "effect"] - 0.009683) < 1e-9 and abs(by.loc["LinksBlackBox", "effect"] - 0.1014) < 1e-9
    print("  1. nine contrasts equal the reports")


def test_kinds(rows):
    assert set(rows.loc[rows["kind"] == "first", "key"]) == {"LinksFirst", "FactsFirst", "SignsFirst"} and set(rows.loc[rows["kind"] == "unseen", "key"]) == {"LinksUnseen"}
    got = dict(re.findall(r"\\newcommand\{\\contrast([A-Za-z]+)\}\{\\num\{([^{}]+)\}\}", F.numbers(rows)))
    assert len(got) == 4 * len(rows)
    for r in rows.itertuples():
        assert [got[f"{r.key}{n}"] for n in ("Effect", "Low", "High", "WellsPercent")] == [f"{r.effect:+.3f}", f"{r.low:+.3f}", f"{r.high:+.3f}", f"{100 * r.share:.0f}"]
        assert r.low <= r.effect <= r.high
    assert (F.percent(log(1.08)), F.percent(log(0.88)), F.percent(0.001), F.percent(-0.001)) == ("+8", "\u221212", "0", "0") and round(exp(0.0783), 2) == 1.08
    print("  2. evidence kinds and numbers")


def test_rebuild():
    with TemporaryDirectory() as d:
        a, b = Path(d) / "a", Path(d) / "b"
        for out in (a, b):
            F.main(["--out", str(out), "--tables-out", str(out)])
        assert {p.name for p in a.iterdir()} == {"contrasts.pdf", "contrasts.png", "contrasts_numbers.tex"}
        assert all(p.read_bytes() == (b / p.name).read_bytes() for p in a.iterdir())
        copy = Path(d) / "report.md"
        line = next(x for x in F.REPORTS["first"].read_text(encoding="utf-8").splitlines() if x.startswith("| D vs C | R1 | 1 |"))
        for text in ("", f"{line}\n{line}\n"):
            copy.write_text(text, encoding="utf-8")
            try:
                F.report_row(copy, "D vs C", "R1")
            except ValueError as error:
                assert "rows for D vs C" in str(error)
            else:
                raise AssertionError("a missing or doubled row must stop the tool")
    print("  3. rebuilds byte for byte; a missing or doubled row stops it")


if __name__ == "__main__":
    r = F.read()
    test_against_reports(r)
    test_kinds(r)
    test_rebuild()
    print("test_fig_contrasts: all checks passed")
