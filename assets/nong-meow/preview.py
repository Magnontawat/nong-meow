"""Flatten renders onto a light background for viewing."""
import glob

from PIL import Image


def flat(path):
    im = Image.open(path).convert("RGBA")
    bg = Image.new("RGBA", im.size, (232, 232, 234, 255))
    bg.alpha_composite(im)
    return bg.convert("RGB")


for name in ("front", "angle"):
    flat(f"preview-{name}.png").save(f"preview-{name}.jpg", quality=93)
frames = [flat(p) for p in sorted(glob.glob("frames/*.png"))]
frames[0].save("preview-idle.gif", save_all=True, append_images=frames[1:], duration=90, loop=0)
