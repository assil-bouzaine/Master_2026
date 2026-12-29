"""Management units of the plain's groundwater (SAGE des nappes du Roussillon), read from the official map.

    PYTHONIOENCODING=utf-8 .venv/bin/python -m src.ingest.management_units

The plan sets its pumping volumes for six management units, but no public file of their borders was found. They are read from map 9 of
its atlas (13 February 2020, page 11): the page is drawn at 250 dpi, placed on real coordinates with the ten towns marked on it
(least squares, town halls of ADMIN EXPRESS), and every 50 m square takes the colour of its pixels. Thin lines and labels take the
colour around them. Two checks stop the script: a town more than MAX_TOWN_M from its place, and a unit whose area differs from the
published one (PAGD, table 3) by more than MAX_AREA.

The borders cut some communes, so a commune gets a share of its pumped territory in each unit, not one unit.

Output: configs/management_units_communes.csv (insee, name, unit, share_of_commune, km2), committed: later runs do not need the map.
"""
import colorsys
import subprocess
import tempfile
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from PIL import Image
from scipy import ndimage

from src.config import RAW, ROOT
from src.ingest import communes as CO
from src.ingest import documents

DOCUMENT = "sage-nappes-roussillon-atlas-2020"
PDF = RAW / "documents" / f"{DOCUMENT}.pdf"
OUT = ROOT / "configs" / "management_units_communes.csv"
PAGE, DPI, GRID_M = 11, 250, 50
MAX_TOWN_M, MAX_AREA = 500, 0.08
# unit -> (hue on the map in degrees, published area in km²)
UNITS = {"Agly-Salanque": (250, 153), "Bordure côtière Nord": (3, 117), "Vallée de la Têt": (58, 185), "Aspres-Réart": (28, 218),
         "Bordure côtière Sud": (118, 133), "Vallée du Tech": (212, 99)}
# town -> town hall in Lambert-93 (ADMINEXPRESS-COG.2020:chef_lieu, read 2026-12-29), north to south as the markers are found
TOWNS = {"Le Barcarès": (702825, 6187756), "Rivesaltes": (689250, 6185292), "Canet-en-Roussillon": (700723, 6178464),
         "Perpignan": (691347, 6177762), "Ille-sur-Têt": (668763, 6174749), "Thuir": (679975, 6170345), "Bages": (691132, 6167357),
         "Elne": (697825, 6166856), "Argelès-sur-Mer": (701729, 6161038), "Céret": (679318, 6154034)}


def page():
    """The map page as an RGB array."""
    if not PDF.exists():
        documents.main(docs={DOCUMENT: documents.DOCS[DOCUMENT]})
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(["pdftoppm", "-r", str(DPI), "-f", str(PAGE), "-l", str(PAGE), "-png", str(PDF), f"{d}/p"], check=True)
        return np.asarray(Image.open(next(Path(d).glob("p*.png"))).convert("RGB")).astype(int)


def markers(im):
    """Centres (column, row) of the red town markers, north to south."""
    lab, _ = ndimage.label((im[..., 0] > 190) & (im[..., 1] < 70) & (im[..., 2] < 70))
    out = []
    for k, s in enumerate(ndimage.find_objects(lab), 1):
        h, w = s[0].stop - s[0].start, s[1].stop - s[1].start
        if 8 <= h <= 40 and 8 <= w <= 40 and (lab[s] == k).sum() > 0.55 * h * w:
            out.append(((s[1].start + s[1].stop) / 2, (s[0].start + s[0].stop) / 2))
    return sorted(out, key=lambda p: p[1])


def placement(im):
    """The 3 x 2 matrix from (x, y, 1) in Lambert-93 to (column, row), and the error of each town in metres."""
    px = np.array(markers(im))
    assert len(px) == len(TOWNS), f"{len(px)} town markers found, {len(TOWNS)} expected"
    a = np.column_stack([np.array(list(TOWNS.values()), dtype=float), np.ones(len(TOWNS))])
    m, *_ = np.linalg.lstsq(a, px, rcond=None)
    err = np.hypot(*(px - a @ m).T) / np.hypot(m[0, 0], m[0, 1])
    return m, dict(zip(TOWNS, err))


def classify(im, m):
    """Unit of every GRID_M square of the map: (x of columns, y of rows, unit number or -1)."""
    x = np.arange(662000, 706000, GRID_M) + GRID_M / 2
    y = np.arange(6150000, 6197000, GRID_M) + GRID_M / 2
    gx, gy = np.meshgrid(x, y)
    p = np.column_stack([gx.ravel(), gy.ravel(), np.ones(gx.size)]) @ m
    col, row = p[:, 0].round().astype(int), p[:, 1].round().astype(int)
    inside = (col >= 0) & (col < im.shape[1]) & (row >= 0) & (row < im.shape[0])
    rgb = np.zeros((len(p), 3), dtype=int)
    rgb[inside] = im[row[inside], col[inside]]
    colours, back = np.unique(rgb, axis=0, return_inverse=True)
    hues = np.array([h for h, _ in UNITS.values()])
    lab = []
    for c in colours:
        h, light, s = colorsys.rgb_to_hls(*(c / 255))
        d = np.abs(h * 360 - hues)
        lab.append(int(np.minimum(d, 360 - d).argmin()) if s > 0.28 and 0.25 < light < 0.93 else -1)
    grid = np.array(lab)[back.ravel()].reshape(gx.shape)
    # majority in a 5 x 5 window, then lines and labels inside the units take the nearest unit
    votes = np.stack([ndimage.uniform_filter((grid == k).astype(float), 5) for k in range(len(UNITS))])
    smooth = np.where(votes.max(axis=0) > 0.2, votes.argmax(axis=0), -1)
    body = ndimage.binary_fill_holes(ndimage.binary_closing(smooth >= 0, iterations=4))
    body = ndimage.binary_opening(body, iterations=4)
    near = ndimage.distance_transform_edt(smooth < 0, return_distances=False, return_indices=True)
    return x, y, np.where(body, smooth[tuple(near)], -1)


def fetch(rebuild=False):
    if OUT.exists() and not rebuild:
        print(f"{OUT.name}: cached")
        return pd.read_csv(OUT, dtype={"insee": str})
    im = page()
    m, err = placement(im)
    print("error at the towns (m):", {k: round(v) for k, v in err.items()})
    x, y, grid = classify(im, m)
    km2 = {u: (grid == k).sum() * GRID_M ** 2 / 1e6 for k, u in enumerate(UNITS)}
    print("area (km²), read / published:", {u: f"{km2[u]:.0f} / {a}" for u, (_, a) in UNITS.items()})
    assert max(err.values()) <= MAX_TOWN_M, "a town is too far from its place"
    bad = {u: round(km2[u] / a - 1, 3) for u, (_, a) in UNITS.items() if abs(km2[u] / a - 1) > MAX_AREA}
    assert not bad, f"areas too different from the published ones: {bad}"
    gx, gy = np.meshgrid(x, y)
    rows = []
    for r in CO.fetch().itertuples():
        x0, y0, x1, y1 = r.geometry.bounds
        near = (gx >= x0) & (gx <= x1) & (gy >= y0) & (gy <= y1) & (grid >= 0)
        if not near.any():
            continue
        k = grid[near][shapely.contains_xy(r.geometry, gx[near], gy[near])]
        for i, n in zip(*np.unique(k, return_counts=True)):
            rows.append({"insee": r.insee, "name": r.name, "unit": list(UNITS)[i], "km2": n * GRID_M ** 2 / 1e6,
                         "share_of_commune": n * GRID_M ** 2 / r.geometry.area})
    t = pd.DataFrame(rows)
    t = t[t["share_of_commune"] >= 0.03]                      # under 3 % is the width of the drawing error
    t = t.sort_values(["insee", "km2"], ascending=[True, False]).round({"km2": 2, "share_of_commune": 3})
    t[["insee", "name", "unit", "share_of_commune", "km2"]].to_csv(OUT, index=False)
    print(f"{OUT.name}: {t['insee'].nunique()} communes, {(t.groupby('insee').size() > 1).sum()} of them in several units")
    return t


if __name__ == "__main__":
    fetch(rebuild=True)
