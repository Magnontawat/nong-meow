"""Shrink the rendered frames into desktop/frames (twice the size they are shown at).

Run with: uv run --with pillow python desktop/frames.py
"""
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT.parent / "assets" / "nong-meow"
CLIPS = {"sleep": (1, 48), "wake": (1, 24), "walk": (1, 36), "play": (30, 100), "sit": (20, 130)}

for clip, (first, last) in CLIPS.items():
    target = ROOT / "frames" / clip
    target.mkdir(parents=True, exist_ok=True)
    for number in range(first, last + 1):
        image = Image.open(SOURCE / clip / f"{clip}_{number:03d}.png").convert("RGBA")
        image.resize((image.width // 2, image.height // 2), Image.LANCZOS).save(target / f"{number:03d}.png", optimize=True)
    print(clip, last - first + 1)
