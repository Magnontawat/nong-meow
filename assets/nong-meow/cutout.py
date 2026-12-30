"""Cut the cat out of reference.png into cutout.png (transparent background)."""
import numpy as np
from PIL import Image
from rembg import new_session, remove
from scipy import ndimage

photo = Image.open("reference.png").convert("RGB")
# the screenshot ends at this row; below it is app chrome
photo = photo.crop((0, 0, photo.width, 930))
cut = remove(photo, session=new_session("isnet-general-use"))
rgba = np.array(cut)
alpha = rgba[:, :, 3]
labels, count = ndimage.label(alpha > 128)
sizes = ndimage.sum(np.ones_like(alpha), labels, range(1, count + 1))
keep = ndimage.binary_dilation(labels == 1 + int(np.argmax(sizes)), iterations=6)
rgba[:, :, 3] = np.where(keep, alpha, 0)
Image.fromarray(rgba).save("cutout.png")
print(cut.size)

# remove the dark fringe left by the black background
a = rgba[:, :, 3].astype(float) / 255
solid = ndimage.binary_erosion(a > 0.9, iterations=7)
iy, ix = ndimage.distance_transform_edt(~solid, return_distances=False, return_indices=True)
edge = (~solid)
rgb = rgba[:, :, :3].copy()
lum = rgb.astype(float).mean(axis=2)
darker = edge & (lum < lum[iy, ix] * 0.82)
rgb[darker] = rgb[iy, ix][darker]
inner = np.clip((ndimage.distance_transform_edt(a > 0.5) - 1.5) / 3.0, 0, 1)
rgba[:, :, :3] = rgb
rgba[:, :, 3] = (np.minimum(a, ndimage.gaussian_filter(inner, 0.8)) * 255).astype(np.uint8)
Image.fromarray(rgba).save("cutout.png")

# depth map: how far each pixel stands out from the flat photo
mask = rgba[:, :, 3] > 20
h, w = mask.shape
# the photo is cut off at the bottom, so that edge must not slope back
padded = np.pad(mask, ((0, 200), (0, 0)), mode="edge")
dist = ndimage.distance_transform_edt(padded)[:h]
R = 170.0
d = np.minimum(dist, R)
depth = np.sqrt(np.maximum(0, d * (2 * R - d))) * 0.75
yy, xx = np.mgrid[0:h, 0:w]
def bulge(cx, cy, rx, ry, height):
    q = 1 - ((xx - cx) / rx) ** 2 - ((yy - cy) / ry) ** 2
    return height * np.sqrt(np.maximum(0, q))
depth += bulge(585, 420, 350, 330, 90) + bulge(590, 545, 150, 110, 60) + bulge(592, 500, 70, 60, 30)
depth = ndimage.gaussian_filter(depth, 9) * ndimage.gaussian_filter(mask.astype(float), 3)
np.save("depth.npy", depth.astype(np.float32))
