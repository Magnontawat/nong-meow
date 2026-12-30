"""sit/*.png -> preview-sit.gif and preview-around.jpg."""
import glob

from PIL import Image


def flat(path, size):
    cat = Image.open(path).convert("RGBA").resize(size, Image.LANCZOS)
    canvas = Image.new("RGBA", size, (232, 232, 234, 255))
    canvas.paste((40, 44, 52, 255), (0, round(size[1] * 0.957), size[0], size[1]))
    canvas.alpha_composite(cat)
    return canvas.convert("RGB")


frames = [flat(p, (600, 450)) for p in sorted(glob.glob("sit/sit_*.png"))]
frames[0].save("preview-sit.gif", save_all=True, append_images=frames[1:], duration=45, loop=0)
around = [flat(p, (384, 288)) for p in sorted(glob.glob("sit/around_*.png"))]
sheet = Image.new("RGB", (384 * len(around), 288))
for i, view in enumerate(around):
    sheet.paste(view, (384 * i, 0))
sheet.save("preview-around.jpg", quality=93)
