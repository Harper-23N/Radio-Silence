"""Colour-blind check: makes a side-by-side of how a figure looks with
normal vision, protanopia, deuteranopia and tritanopia.

    python -I code/cvd_check.py figs/f2_forest.png figs/f3_km.png
Writes figs/<name>_cvd.png next to each input.
"""
import sys, os
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from daltonlens import simulate

sim = simulate.Simulator_Machado2009()
kinds = [("normal", None), ("protan", simulate.Deficiency.PROTAN),
         ("deutan", simulate.Deficiency.DEUTAN), ("tritan", simulate.Deficiency.TRITAN)]

for path in sys.argv[1:]:
    im = np.asarray(Image.open(path).convert("RGB"))
    panels = []
    for name, kind in kinds:
        out = im if kind is None else sim.simulate_cvd(im, kind, severity=1.0)
        p = Image.fromarray(out); ImageDraw.Draw(p).text((p.width - 12, p.height - 12), name.upper(), anchor="rb", fill=(200, 0, 0), font=ImageFont.load_default(size=max(24, im.shape[0] // 25)))
        panels.append(p)
    w, h = panels[0].size
    sheet = Image.new("RGB", (w * 2, h * 2), "white")
    for i, p in enumerate(panels):
        sheet.paste(p, ((i % 2) * w, (i // 2) * h))
    root, _ = os.path.splitext(path)
    sheet.save(root + "_cvd.png"); print("wrote", root + "_cvd.png")