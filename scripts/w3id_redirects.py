"""Write docs/w3id/lulcw/.htaccess: one redirect for every address of ontology/catalog-v001.xml, plus the shapes and the rules.

    .venv/bin/python scripts/w3id_redirects.py [--check]        # --check: exit 1 if the stored file is not the one the catalog asks for

The file goes to w3id.org by a pull request that only Assil can open (docs/w3id/README.md). Targets are files of the public repository, branch main.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "w3id" / "lulcw" / ".htaccess"
BASE, REPO = "https://w3id.org/lulcw", "https://raw.githubusercontent.com/assil-bouzaine/Master_2026/main/ontology/"
HEAD = """# w3id.org/lulcw: the LULC-Water network of ontologies (SAVE Water, PRIMA), Master's thesis.
# Maintainer: https://github.com/assil-bouzaine
# Every IRI of ontology/catalog-v001.xml is redirected to its file in the public repository. Written by scripts/w3id_redirects.py.
Options +FollowSymLinks
RewriteEngine on
"""


def redirects():
    """[(path after w3id.org/lulcw/, file under ontology/)]: the catalog, then the shapes and the rules, which nothing imports."""
    pairs = re.findall(r'<uri name="([^"]+)" uri="([^"]+)"', (ROOT / "ontology" / "catalog-v001.xml").read_text(encoding="utf-8"))
    own = [(iri[len(BASE):].lstrip("/"), f) for iri, f in pairs if iri == BASE or iri.startswith(BASE + "/")]
    return own + [("shapes", "shapes/lulcw-shapes.ttl"), ("rules", "rules/lulcw-rules.ttl")]


def text():
    lines = [HEAD, "# the bridging module: hash IRIs such as https://w3id.org/lulcw#Piezometer land on the first line"]
    for path, f in redirects():
        if not (ROOT / "ontology" / f).exists():
            raise FileNotFoundError(f"ontology/{f}, the target of {BASE}/{path}")
        assert re.fullmatch(r"[a-z0-9/-]*", path), f"{path}: a character that a redirect rule would read as a pattern"
        lines.append(f"RewriteRule ^{path}$ {REPO}{f} [R=302,L]")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    if "--check" in sys.argv[1:]:
        same = OUT.exists() and OUT.read_text(encoding="utf-8") == text()
        print(f"{len(redirects())} redirects: {'current' if same else 'STALE, run scripts/w3id_redirects.py'}")
        sys.exit(not same)
    OUT.write_text(text(), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}: {len(redirects())} redirects")
