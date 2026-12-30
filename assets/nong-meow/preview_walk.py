"""Make preview gifs from walk/*.png and play/*.png."""
import glob

from PIL import Image


def load(folder, size):
    return [Image.open(p).convert("RGBA").resize(size, Image.LANCZOS) for p in sorted(glob.glob(folder + "/*.png"))]


def flat(cat, size, at, floor):
    canvas = Image.new("RGBA", size, (232, 232, 234, 255))
    canvas.paste((40, 44, 52, 255), (0, floor, size[0], size[1]))     # stand-in for the taskbar
    canvas.alpha_composite(cat, (max(at, 0), 0), (max(-at, 0), 0))
    return canvas.convert("RGB")


def save(path, shots):
    shots[0].save(path, save_all=True, append_images=shots[1:], duration=33, loop=0)


walk = load("walk", (480, 360))
flat(Image.open(sorted(glob.glob("walk/*.png"))[0]).convert("RGBA"), (960, 720), 0, 702).save("preview-walk.jpg", quality=93)
step = 2.1 / 0.64 / 14.4 * 480 / len(walk)
save("preview-walk.gif", [flat(walk[i % len(walk)], (880, 376), round(-200 + i * step), 344)
                          for i in range(len(walk) * 5)])
play = load("play", (720, 405))
if play:
    save("preview-play.gif", [flat(f, (720, 420), 0, 385) for f in play])
