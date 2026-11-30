"""3D plates for the motion reel, drawn in code with the claude-drawing-skill soft3d renderer (local, free).
usage: ~/vagent-render/draw-venv/bin/python -B art.py <out_dir>"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path.home() / ".claude/skills/claude-drawing-skill/lib"))
from soft3d import Soft3D

out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
SEA = ["#2b2926", "#33302c", "#3d332e", "#9a4527", "#d97757", "#efe6d6"]
for name, word, size in (("q", "؟", 2.6), ("demo", "DEMO", 1.05)):
    s = Soft3D(1080, 1920, seed=7, eye=(0, 2.7, -8.2), target=(0, 0.75, 0.4), fov=40, record=False)
    s.floor("#1a1917")
    s.ball_field(-7, 7, -5, 24, r=0.13, colours=SEA, weights=[34, 26, 18, 10, 6, 3])
    w = s.text(word if name == "demo" else "?", at=(0, 0.05, 0.5), size=size, depth=0.5, colour="#e0764f")
    s.part(heap=0.1)
    for x, z, r, c in ((-1.5, -0.4, .2, "#efe6d6"), (1.4, 0.0, .24, "#d97757"), (0.9, -1.1, .15, "#efe6d6")):
        s.drop(x, z, r, c)
    s.sky("#141413", "#3a2a23", haze=30, haze_start=8)
    s.key(-40, 50, strength=2.5); s.rim(150, 24, "#ffb597", strength=1.4)
    s.lens(focus=w, aperture=0.005); s.film(bloom=0.18, vignette=0.28)
    s.save(str(out / f"{name}.jpg"), quality=92, ss=1.25); print(name, "ok")
