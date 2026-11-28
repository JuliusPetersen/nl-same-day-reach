"""Render the map: who is within the same-day threshold today, who the best new site adds,
and where residents live inside a zero-emission zone. One pixel = 1 km x 1 km (RD New).
Transparent background so the page works on light and dark surfaces.
"""
import json
import pathlib
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from build import ORIGINS, attach_zones, load_cells, load_zones  # noqa: E402
from model import radius_m, reach_mask  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "public" / "img"
PX = 1000
SCALE = 2  # 2 screen pixels per km, crisp on phones
COLORS = {"today": (31, 120, 140), "new": (214, 126, 32), "zone": (196, 40, 74), "base": (128, 134, 140)}


def main():
    s = json.loads((ROOT / "public" / "data" / "summary.json").read_text())
    T = s["threshold_min"]
    a, b = s["calibration"]["a"], s["calibration"]["b"]
    R = radius_m(T, a, b)
    pick = s["thresholds"][str(T)]["picks"][0]
    cells = attach_zones(load_cells(), load_zones())
    xy = cells[["x", "y"]].to_numpy()
    pop = cells["pop"].to_numpy()
    today = reach_mask(xy, list(ORIGINS.values()), R)
    new = reach_mask(xy, [(pick["x"], pick["y"])], R) & ~today
    zone = cells.in_ze.to_numpy()

    # one stray CBS cell sits far south of Limburg; keep the mainland frame
    keep = xy[:, 1] > 300000
    xy, pop, today, new, zone = xy[keep], pop[keep], today[keep], new[keep], zone[keep]
    x0, y1 = xy[:, 0].min(), xy[:, 1].max()
    col = ((xy[:, 0] - x0) // PX).astype(int)
    row = ((y1 - xy[:, 1]) // PX).astype(int)
    w, h = col.max() + 1, row.max() + 1

    def grid(mask):
        g = np.zeros((h, w))
        np.add.at(g, (row, col), pop * mask)
        return g

    tot, gt, gn, gz = grid(np.ones(len(pop), bool)), grid(today), grid(new), grid(zone)
    img = np.zeros((h, w, 4), dtype=np.uint8)
    has = tot > 0
    img[has, :3] = COLORS["base"]
    img[has, 3] = 70
    for key, g in (("today", gt), ("new", gn)):
        m = g > tot * 0.5
        img[m, :3] = COLORS[key]
        img[m, 3] = 235
    z = gz > tot * 0.3
    img[z, :3] = COLORS["zone"]
    img[z, 3] = 255
    im = Image.fromarray(img).resize((w * SCALE, h * SCALE), Image.NEAREST)
    OUT.mkdir(parents=True, exist_ok=True)
    im.save(OUT / "reach-map.png", optimize=True)
    # site markers as fractions of the image, for the page overlay
    marks = {k: [round((v[0] - x0) / PX / w, 4), round((y1 - v[1]) / PX / h, 4)] for k, v in ORIGINS.items()}
    marks["best_new_site"] = [round((pick["x"] - x0) / PX / w, 4), round((y1 - pick["y"]) / PX / h, 4)]
    (ROOT / "public" / "data" / "map_marks.json").write_text(json.dumps({"size": [int(w * SCALE), int(h * SCALE)], "marks": {k: [float(c) for c in v] for k, v in marks.items()}}))
    print(im.size, marks)


if __name__ == "__main__":
    main()
