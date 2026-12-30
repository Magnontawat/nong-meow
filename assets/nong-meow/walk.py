"""Full-body walking Nong Meow, entirely 3D. The photo is only a colour and proportion reference.

Run cutout.py first, then:
  blender --background --factory-startup --python walk.py [-- --test]
Writes nong-meow-walk.blend, walk/*.png (one walk cycle, facing right) and turn_*.png.
"""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Euler, Matrix
from mathutils import Vector, noise
from mathutils.bvhtree import BVHTree

OUT = os.path.dirname(os.path.abspath(__file__))
TEST = "--test" in sys.argv
SIT = "--sit" in sys.argv
SLEEP = "--sleep" in sys.argv
FRAMES = 24
rng = np.random.default_rng(3)
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# ---------- colour reference ----------
photo = bpy.data.images.load(os.path.join(OUT, "cutout.png"))
W, H = photo.size
pixels = np.array(photo.pixels[:], dtype=np.float32).reshape(H, W, 4)[::-1].copy()


def blur(a, r):
    for axis in (0, 1):
        for _ in range(2):
            pad = np.pad(a, [(r + 1, r) if k == axis else (0, 0) for k in (0, 1)], mode="edge")
            c = np.cumsum(pad, axis=axis)
            n = 2 * r + 1
            a = (np.take(c, range(n, n + a.shape[axis]), axis) -
                 np.take(c, range(0, a.shape[axis]), axis)) / n
    return a


yy, xx = np.mgrid[0:H, 0:W]
known = pixels[:, :, 3] > 0.97
for cx, cy, rx, ry in ((481, 382, 72, 58), (729, 409, 72, 58), (593, 505, 55, 42), (590, 565, 60, 24)):
    known &= ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2 > 1
# thin bright strokes (whiskers) stand out from their surroundings
lum = pixels[:, :, :3].mean(axis=2)
around = blur(lum * known, 6) / np.maximum(blur(known.astype(float), 6), 1e-3)
known &= ~((lum - around > 0.045) & (yy > 430))
FUR_MAP = np.zeros((H, W, 3))
filled = np.zeros((H, W), bool)
for radius in (5, 14, 36, 90, 220):
    weight = blur(known.astype(float), radius)
    layer = np.stack([blur(pixels[:, :, c] * known, radius) for c in range(3)], 2)
    use = ~filled & (weight > 0.05)
    FUR_MAP[use] = layer[use] / weight[use][:, None]
    filled |= use


def to_linear(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def linear(hex_color):
    return to_linear(np.array([int(hex_color[i:i + 2], 16) / 255 for i in (0, 2, 4)]))


def sample_at(x, y, r=16):
    return to_linear(np.median(FUR_MAP[y - r:y + r, x - r:x + r].reshape(-1, 3), axis=0))


BACK = sample_at(150, 620)
SIDE = sample_at(260, 760)
PALE = sample_at(600, 700) * 0.4 + to_linear(np.array((0.98, 0.88, 0.72))) * 0.6
STRIPE = sample_at(625, 250)


# ---------- materials ----------
def surface_material(name, rough, emission, coat=0.0, color=None, specular=0.08):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Specular IOR Level"].default_value = specular
    bsdf.inputs["Coat Weight"].default_value = coat
    bsdf.inputs["Coat Roughness"].default_value = 0.02
    bsdf.inputs["Emission Strength"].default_value = emission
    if color is None:
        attr = nodes.new("ShaderNodeAttribute")
        attr.attribute_name = "Col"
        links.new(attr.outputs["Color"], bsdf.inputs["Base Color"])
        links.new(attr.outputs["Color"], bsdf.inputs["Emission Color"])
    else:
        bsdf.inputs["Base Color"].default_value = (*color, 1)
        bsdf.inputs["Emission Color"].default_value = (*color, 1)
    return mat


def fur_material():
    return surface_material("fur", 0.7, 0.27)


FUR = fur_material()


def empty(name, location, parent=None):
    obj = bpy.data.objects.new(name, None)
    scene.collection.objects.link(obj)
    obj.location, obj.parent = location, parent
    return obj


# ---------- furry parts ----------
def ellipsoid(center, radius):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, location=center)
    obj = bpy.context.object
    obj.scale = radius
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return obj


def chain(points, radii, steps=8):
    parts = []
    for i in range(len(points) - 1):
        a, b = Vector(points[i]), Vector(points[i + 1])
        for s in range(steps):
            t = s / steps
            parts.append(ellipsoid(a.lerp(b, t), (radii[i] * (1 - t) + radii[i + 1] * t,) * 3))
    parts.append(ellipsoid(points[-1], (radii[-1],) * 3))
    return parts


def merge(name, parts):
    bpy.ops.object.select_all(action="DESELECT")
    for p in parts:
        p.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()
    obj = bpy.context.object
    obj.name = name
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    obj.data.remesh_voxel_size = 0.12
    bpy.ops.object.voxel_remesh()
    mod = obj.modifiers.new("smooth", "SMOOTH")
    mod.iterations, mod.factor = 10, 0.6
    bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.ops.object.shade_smooth()
    return obj


def set_colors(data, colors, domain):
    rgba = np.ones((len(colors), 4), np.float32)
    rgba[:, :3] = colors
    data.attributes.new("Col", "FLOAT_COLOR", domain).data.foreach_set("color", rgba.ravel())


def furry(obj, parent, count, length, flow, color_at):
    mesh = obj.data
    mesh.calc_loop_triangles()
    co = np.array([v.co for v in mesh.vertices])
    normals = np.array([v.normal for v in mesh.vertices])
    tris = np.array([t.vertices for t in mesh.loop_triangles])
    a, b, c = co[tris[:, 0]], co[tris[:, 1]], co[tris[:, 2]]
    area = np.linalg.norm(np.cross(b - a, c - a), axis=1)
    pick = rng.choice(len(tris), count, p=area / area.sum())
    u, v = rng.random(count), rng.random(count)
    over = u + v > 1
    u[over], v[over] = 1 - u[over], 1 - v[over]
    w = np.stack([1 - u - v, u, v], 1)[:, :, None]
    p = (co[tris[pick]] * w).sum(1)
    n = (normals[tris[pick]] * w).sum(1)
    n /= np.linalg.norm(n, axis=1)[:, None]
    f = flow(p) if callable(flow) else np.tile(np.array(flow, float), (count, 1))
    f = f - n * (f * n).sum(1)[:, None]
    f /= np.linalg.norm(f, axis=1)[:, None] + 1e-9
    clump = np.array([noise.noise_vector(Vector(q) * 1.8) for q in p])
    jitter = rng.normal(0, 0.12, p.shape)
    lengths = length * rng.uniform(0.7, 1.25, count)
    start = n * 0.45 + f * 0.75 + jitter + clump * 0.2
    end = n * 0.12 + f + jitter + clump * 0.3
    strands = np.stack([p + lengths[:, None] * (start * t + (end - start) * t * t * 0.5)
                        for t in np.linspace(0, 1, 4)], 1)
    colors = color_at(p) * rng.uniform(0.9, 1.1, (count, 1))

    curves = bpy.data.hair_curves.new(obj.name + "_fur")
    curves.add_curves([4] * count)
    curves.attributes["position"].data.foreach_set("vector", strands.astype(np.float32).ravel())
    radius = curves.attributes.get("radius") or curves.attributes.new("radius", "FLOAT", "POINT")
    radius.data.foreach_set("value", np.tile(np.linspace(0.011, 0.002, 4), count).astype(np.float32))
    set_colors(curves, colors, "CURVE")
    curves.materials.append(FUR)
    hair = bpy.data.objects.new(obj.name + "_fur", curves)
    scene.collection.objects.link(hair)
    hair.parent = parent

    set_colors(mesh, color_at(co) * 0.9, "POINT")
    mesh.materials.append(FUR)
    obj.parent = parent
    return obj, co, curves, strands


def mix(a, b, t):
    t = np.clip(t, 0, 1)[:, None]
    return a * (1 - t) + b * t


def grain(p, scale):
    return np.array([noise.noise(Vector(q) * scale) for q in p])


def body_color(p):
    x, y, z = p.T
    color = np.tile(SIDE, (len(p), 1))
    color = mix(color, BACK, (z - 4.2) * 0.6 + grain(p, 0.8) * 0.35)
    bands = np.sin(x * 2.6 + z * 0.8 + grain(p, 0.6) * 2.5)
    color = mix(color, STRIPE, (bands - 0.35) * (z - 4.4) * 0.5)
    color = mix(color, PALE, (3.4 - z) * 0.65)
    chest = 1 - np.sqrt(((x - 1.0) / 2.2) ** 2 + ((z - 3.8) / 2.4) ** 2)
    color = mix(color, PALE, chest * 2.2)
    return color * (1 + grain(p, 5.0) * 0.12)[:, None]


# ---------- where the head sits ----------
TILT = math.radians(6)          # the reference photo is tilted this much
HEAD_SCALE = 0.70
HEAD_YAW = math.radians(50)     # 0 would face the camera, 90 is pure profile
HEAD_AT = Vector((1.25, -0.15, 6.15))


def head_matrix(move=(0.0, 0.0), nod=0.0, roll=0.0, turn=0.0):
    return (Matrix.Translation(HEAD_AT + Vector((move[0], 0, move[1]))) @
            Euler((nod, roll, HEAD_YAW + turn), "XYZ").to_matrix().to_4x4() @
            Matrix.Scale(HEAD_SCALE, 4))


HEAD_REST = head_matrix()
TO_LOCAL = np.array(HEAD_REST.inverted())


def to_local(p):
    return p @ TO_LOCAL[:3, :3].T + TO_LOCAL[:3, 3]


EYE_X, EYE_Z, EYE_W, EYE_UP, EYE_LOW, SLANT = 1.24, 0.52, 0.60, 0.41, 0.42, 0.09
NOSE_Z = -0.55


def head_color(p):
    x, y, z = p.T
    u, v = x * 100, -z * 100
    px = (599 + u * math.cos(TILT) - v * math.sin(TILT)).astype(int).clip(0, W - 1)
    py = (450 + u * math.sin(TILT) + v * math.cos(TILT)).astype(int).clip(0, H - 1)
    color = to_linear(FUR_MAP[py, px])
    # forehead tabby lines and finer grain, lost when the reference was smoothed
    for center, slant in ((0.0, 0.0), (-0.45, 0.22), (0.45, -0.22)):
        line = np.clip(1 - np.abs(x - center - slant * (z - 1.9) + grain(p, 1.6) * 0.18) / 0.17, 0, 1)
        color = mix(color, STRIPE, line * np.clip(z - 1.25, 0, 1) * 1.1 * (y < -0.6))
    cream = np.tile(linear("FBE6C8"), (len(p), 1))
    muzzle = 1 - np.sqrt((x / 1.45) ** 2 + ((z + 1.45) / 0.95) ** 2)
    color = mix(color, cream, muzzle * 2.2 * (y < -0.8))
    color = mix(color, cream, (-1.6 - z) * 0.9)
    for side in (-1, 1):
        ring = 1 - np.abs(np.hypot((x - side * EYE_X) / 0.95, (z - EYE_Z + 0.05) / 0.72) - 1) / 0.45
        color = mix(color, cream, np.clip(ring, 0, 1) * 0.55 * (y < -0.8))
    # the face pattern must not wrap round to the back of the head
    plain = mix(np.tile(SIDE, (len(p), 1)), BACK, (z - 0.5) * 0.45)
    color = mix(color, plain, (y + 0.6) * 0.8)
    return color * (1 + grain(p, 6.0) * 0.14 + grain(p, 2.2) * 0.07)[:, None]


root = empty("cat", (0, 0, 0))
torso = empty("torso", (0, 0, 0), root)

# name, hip (x, z), middle joint, ankle, y, phase of a four-beat walk, bend
LEGS = [("hind_near", (-4.5, 3.6), (-5.05, 2.0), (-4.55, 0.62), -1.25, 0.00),
        ("front_near", (0.45, 3.5), (0.70, 1.95), (0.50, 0.62), -1.15, 0.25),
        ("hind_far", (-3.5, 3.6), (-4.05, 2.0), (-3.55, 0.62), 1.20, 0.50),
        ("front_far", (-0.85, 3.5), (-0.60, 1.95), (-0.80, 0.62), 1.15, 0.75)]
TAIL = np.array([(-6.3, 4.5), (-7.4, 4.9), (-8.0, 5.8), (-8.1, 6.9), (-7.8, 7.9), (-7.3, 8.6)])
TAIL_R = [0.95, 0.80, 0.74, 0.68, 0.60, 0.48]

parts = [ellipsoid((-0.9, 0, 3.7), (2.6, 1.9, 1.9)), ellipsoid((0.5, 0, 4.0), (1.7, 1.7, 1.9)),
         ellipsoid((0.5, -0.05, 4.9), (1.8, 1.65, 1.8)), ellipsoid((0.95, -0.1, 5.5), (1.65, 1.6, 1.65)),
         ellipsoid((-0.75, 0, 5.05), (1.75, 1.7, 1.55)), ellipsoid((0.0, 0, 5.75), (1.45, 1.5, 1.35)),
         ellipsoid((-2.5, 0, 4.0), (2.5, 2.1, 2.2)),
         ellipsoid((-3.7, 0, 4.0), (2.6, 2.15, 2.2)), ellipsoid((-4.6, 0, 4.0), (2.15, 2.15, 2.25))]
for name, hip, joint, ankle, y, phase in LEGS:
    hind = name.startswith("hind")
    parts += chain([(hip[0], y * 0.95, hip[1]), (joint[0], y, joint[1]), (ankle[0], y, ankle[1])],
                   [1.20 if hind else 0.95, 0.70 if hind else 0.68, 0.56], steps=12)
    parts.append(ellipsoid((ankle[0] + 0.28, y, 0.44), (0.82, 0.66, 0.46)))
parts += chain([(x, 0, z) for x, z in TAIL], TAIL_R, steps=9)
for center, radius in (((0, 0.1, 0.55), (3.05, 2.55, 2.70)), ((-1.45, -0.45, -0.65), (1.90, 1.75, 1.55)),
                       ((1.45, -0.45, -0.65), (1.90, 1.75, 1.55)), ((0, -0.30, -1.35), (2.40, 1.75, 1.25)),
                       ((0, -1.90, -0.25), (0.85, 0.95, 1.00)), ((-0.50, -2.45, -1.00), (0.75, 0.65, 0.55)),
                       ((0.50, -2.45, -1.00), (0.75, 0.65, 0.55)), ((0, -2.20, -1.62), (0.62, 0.55, 0.45))):
    part = ellipsoid(center, radius)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    part.data.transform(HEAD_REST)
    parts.append(part)
creature = merge("creature", parts)


def smooth(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def leg_weight(p):
    """How much each leg owns each point: (4, count)."""
    x, y, z = p.T
    weights = []
    for name, hip, joint, ankle, ly, phase in LEGS:
        axis = np.interp(z, [ankle[1], joint[1], hip[1]], [ankle[0], joint[0], hip[0]])
        reach = smooth((1.75 - np.abs(x - axis)) / 0.8) * smooth((y * np.sign(ly) + 0.1) / 0.7)
        weights.append(reach * smooth((hip[1] - z) / 1.5))
    weights = np.array(weights)
    return weights / np.maximum(weights.sum(0), 1)


def tail_param(p):
    """(weight, segment position) of points that belong to the tail."""
    xz = p[:, [0, 2]]
    best, where = np.full(len(p), 1e9), np.zeros(len(p))
    for k in range(len(TAIL) - 1):
        a, b = TAIL[k], TAIL[k + 1]
        u = np.clip((xz - a) @ (b - a) / ((b - a) @ (b - a)), 0, 1)
        d = np.linalg.norm(xz - (a + u[:, None] * (b - a)), axis=1)
        closer = d < best
        best[closer], where[closer] = d[closer], k + u[closer]
    weight = smooth((1.35 - best) / 0.5) * smooth((-6.0 - p[:, 0]) / 0.8)
    return weight, where


def head_weight(p, reach=1.34):
    """1 on the head, fading out down the neck."""
    d = np.linalg.norm(to_local(p) / np.array((3.15, 2.95, 2.90)), axis=1)
    return smooth((reach - d) / 0.36)


def creature_color(p):
    color = body_color(p)
    low = smooth((2.2 - p[:, 2]) / 1.6)
    color = mix(color, np.tile(PALE, (len(p), 1)), low * 0.85)
    weight, where = tail_param(p)
    rings = mix(np.tile(BACK, (len(p), 1)), STRIPE, np.sin(where * 4.2 + grain(p, 1.0)) - 0.1)
    color = mix(color, rings, weight)
    far = 1 - 0.14 * smooth((p[:, 1] - 0.2) / 0.8) * smooth((2.6 - p[:, 2]) / 1.0)
    color = color * far[:, None]
    w = head_weight(p)[:, None]
    return color * (1 - w) + head_color(to_local(p)) * w


def creature_flow(p):
    flow = np.tile(np.array((-1.0, 0, -0.45)), (len(p), 1))
    legs = leg_weight(p).sum(0)
    flow = flow * (1 - legs)[:, None] + np.array((0.05, 0, -1.0)) * legs[:, None]
    weight, where = tail_param(p)
    along = np.diff(TAIL, axis=0)[np.minimum(where.astype(int), len(TAIL) - 2)]
    along = np.stack([along[:, 0], np.zeros(len(p)), along[:, 1]], 1)
    return flow * (1 - weight)[:, None] + along * weight[:, None]




def coat(obj):
    mesh = obj.data
    mesh.calc_loop_triangles()
    co = np.array([v.co for v in mesh.vertices])
    normals = np.array([v.normal for v in mesh.vertices])
    tris = np.array([t.vertices for t in mesh.loop_triangles])
    a, b, c = co[tris[:, 0]], co[tris[:, 1]], co[tris[:, 2]]
    area = np.linalg.norm(np.cross(b - a, c - a), axis=1)
    dense = 1 + 1.6 * head_weight((a + b + c) / 3, 1.2)      # finer fur on the face
    count = 620000
    pick = rng.choice(len(tris), count, p=area * dense / (area * dense).sum())
    u, v = rng.random(count), rng.random(count)
    over = u + v > 1
    u[over], v[over] = 1 - u[over], 1 - v[over]
    w = np.stack([1 - u - v, u, v], 1)[:, :, None]
    p = (co[tris[pick]] * w).sum(1)
    n = (normals[tris[pick]] * w).sum(1)
    n /= np.linalg.norm(n, axis=1)[:, None]

    head = head_weight(p)
    q = to_local(p)
    x, y, z = q.T
    face_flow = q - np.array((0, -3.0, -0.6))
    face_flow[:, 2] -= 0.5 + np.clip(-0.6 - z, 0, 1) * 2.0
    face_flow = face_flow @ np.array(HEAD_REST.to_3x3()).T
    face_flow /= np.linalg.norm(face_flow, axis=1)[:, None] + 1e-9
    flow = creature_flow(p)
    flow = flow * (1 - head)[:, None] + face_flow * head[:, None]
    flow -= n * (flow * n).sum(1)[:, None]
    flow /= np.linalg.norm(flow, axis=1)[:, None] + 1e-9

    # short on the face, long on the cheeks, bare over eyes and nose
    face = np.hypot(x, z - NOSE_Z)
    length = np.clip(0.09 + (face - 0.4) * 0.12, 0.09, 0.30)
    length += np.clip((np.abs(x) - 1.6) * 0.5, 0, 1) * np.clip((0.4 - z) * 0.8, 0, 1) * 0.36
    length += np.clip((-1.6 - z) * 0.8, 0, 1) * 0.22
    front = y < -1.0
    for side in (-1, 1):
        d = np.hypot(x - side * EYE_X, (z - EYE_Z) * 1.3)
        length = np.where(front, np.minimum(length, 0.05 + np.clip(d - EYE_W, 0, 2) * 0.30), length)
        t = side * (x - side * EYE_X) / (EYE_W * 1.08)
        h = z - EYE_Z - t * EYE_W * SLANT
        edge = np.clip(1 - t * t, 0, 1)
        opening = (np.abs(t) < 1) & (h < EYE_UP * 1.08 * edge ** 0.62) & (h > -EYE_LOW * 1.08 * edge ** 0.8)
        length[opening & front] = 0
    length[(np.hypot(x / 0.40, (z - NOSE_Z + 0.05) / 0.30) < 1) & front] = 0
    length = 0.34 * (1 - head) + length * head
    keep = ~((length < 0.012) | ((head > 0.5) & (length < 0.02)))
    p, n, flow, length, head = p[keep], n[keep], flow[keep], length[keep], head[keep]
    count = len(p)

    jitter = rng.normal(0, 0.11, p.shape)
    clump = np.array([noise.noise_vector(Vector(k) * 2.2) for k in p])
    lengths = length * rng.uniform(0.75, 1.25, count)
    start = n * 0.43 + flow * 0.75 + jitter + clump * 0.14
    end = n * 0.12 + flow + jitter + clump * 0.24
    strands = np.stack([p + lengths[:, None] * (start * t + (end - start) * t * t * 0.5)
                        for t in np.linspace(0, 1, 4)], 1)
    colors = creature_color(p) * rng.uniform(0.89, 1.11, (count, 1))
    curves = bpy.data.hair_curves.new("creature_fur")
    curves.add_curves([4] * count)
    curves.attributes["position"].data.foreach_set("vector", strands.astype(np.float32).ravel())
    radius = curves.attributes.get("radius") or curves.attributes.new("radius", "FLOAT", "POINT")
    width = 0.011 * (1 - head) + 0.0064 * head
    radius.data.foreach_set("value", (width[:, None] * np.linspace(1, 0.18, 4)).astype(np.float32).ravel())
    set_colors(curves, colors, "CURVE")
    curves.materials.append(FUR)
    hair_obj = bpy.data.objects.new("creature_fur", curves)
    scene.collection.objects.link(hair_obj)
    set_colors(mesh, creature_color(co) * 0.9, "POINT")
    mesh.materials.clear()
    mesh.materials.append(FUR)
    return co, strands


rest_co, rest_strands = coat(creature)
creature.parent = torso

# eyes, nose and whiskers are placed on this very surface
tree = BVHTree.FromPolygons([tuple(k) for k in to_local(rest_co)],
                            [tuple(poly.vertices) for poly in creature.data.polygons])


class Skin:
    """Precomputed weights for one set of points."""

    def __init__(self, p):
        self.p = p
        self.legs = leg_weight(p)
        self.tail, self.where = tail_param(p)
        self.head = head_weight(p, 1.42) * (1 - self.tail)


def bone(p, rest, posed, angle):
    c, s = np.cos(angle), np.sin(angle)
    d = p[:, [0, 2]] - rest
    out = p.copy()
    out[:, 0] = posed[0] + c * d[:, 0] - s * d[:, 1]
    out[:, 2] = posed[1] + s * d[:, 0] + c * d[:, 1]
    return out


def direction(v):
    return math.atan2(v[1], v[0])


STRIDE, DUTY, LIFT = 2.1, 0.64, 0.75


def paw_path(u):
    """Offset of the paw from rest, and toe curl, at phase u of a step."""
    if u < DUTY:                      # planted: slides back at walking speed
        return STRIDE * (0.5 - u / DUTY), 0.0, 0.0
    k = (u - DUTY) / (1 - DUTY)       # swinging forward in an arc
    ease = k * k * (3 - 2 * k)
    return STRIDE * (ease - 0.5), LIFT * math.sin(math.pi * k) ** 1.2, -0.9 * math.sin(math.pi * k) ** 1.5


def two_bone(hip, target, l1, l2, bend):
    d = target - hip
    dist = min(max(np.linalg.norm(d), abs(l1 - l2) + 1e-3), l1 + l2 - 1e-3)
    base = math.atan2(d[1], d[0])
    a = math.acos(max(-1.0, min(1.0, (l1 * l1 + dist * dist - l2 * l2) / (2 * l1 * dist))))
    joint = hip + l1 * np.array((math.cos(base + bend * a), math.sin(base + bend * a)))
    ankle = hip + dist * np.array((math.cos(base), math.sin(base)))
    return joint, ankle


SIT_PIVOT, SIT_ANGLE, SIT_DROP = np.array((-4.5, 2.2)), math.radians(18), 1.45


def sit_points(p, sit):
    """Where points of the standing body go as the cat sits down (x, y, z)."""
    a = SIT_ANGLE * sit
    out = p.copy()
    dx, dz = p[:, 0] - SIT_PIVOT[0], p[:, 2] - SIT_PIVOT[1]
    out[:, 0] = SIT_PIVOT[0] + math.cos(a) * dx - math.sin(a) * dz
    out[:, 2] = SIT_PIVOT[1] + math.sin(a) * dx + math.cos(a) * dz - SIT_DROP * sit
    return out


def sit_xz(point, sit):
    return sit_points(np.array([(point[0], 0.0, point[1])]), sit)[0][[0, 2]]


def pose(skin, st):
    sit = st.get("sit", 0.0)
    lie = st.get("lie", 0.0)
    curl_up = max(sit, lie)
    p = skin.p
    bob, t = st["bob"], st["time"]
    body = p.copy()
    breath = math.sin(2 * math.pi * t * 2) * (1 + 1.6 * lie)
    chest = np.exp(-((p[:, 0] + 2.0) / 3.0) ** 2)
    body[:, 1] *= 1 + 0.018 * breath * chest
    hips = np.exp(-((p[:, 0] + 4.4) / 1.8) ** 2)
    front = smooth((p[:, 0] + 4.0) / 4.5)
    body[:, 2] += bob + 0.05 * breath * chest * smooth((p[:, 2] - 3.0) / 2) - st["crouch"] * front \
        + st["crouch"] * 0.25 * hips + 0.10 * st["gait"] * math.sin(4 * math.pi * t + 1.3) * hips
    body[:, 1] += st["wiggle"] * hips
    body = sit_points(body, sit)
    body[:, 2] = np.maximum(body[:, 2] - 1.55 * lie, 0.12 * curl_up)

    total = skin.legs.sum(0)
    out = body * (1 - total)[:, None]
    for weight, (name, hip, joint, ankle, y, phase), (dx, dz, curl) in zip(skin.legs, LEGS, st["paws"]):
        hip, joint, ankle = np.array(hip), np.array(joint), np.array(ankle)
        forward = name.startswith("front")
        posed_hip = sit_xz(hip, sit) + (0, bob + (-st["crouch"] if forward else st["crouch"] * 0.25))
        l1, l2 = np.linalg.norm(joint - hip), np.linalg.norm(ankle - joint)
        posed_hip = posed_hip - (0, 1.55 * lie)
        posed_joint, posed_ankle = two_bone(posed_hip, ankle + (dx, dz), l1, l2, 1.0 if forward else -1.0)
        if forward and lie > 0:          # elbows fold back under the chest
            other, _ = two_bone(posed_hip, ankle + (dx, dz), l1, l2, -1.0)
            posed_joint = posed_joint * (1 - lie) + other * lie
        upper = bone(p, hip, posed_hip, direction(posed_joint - posed_hip) - direction(joint - hip))
        lower = bone(p, joint, posed_joint, direction(posed_ankle - posed_joint) - direction(ankle - joint))
        paw = bone(p, ankle, posed_ankle, curl)
        k = smooth((joint[1] + 0.5 - p[:, 2]) / 1.0)[:, None]
        limb = upper * (1 - k) + lower * k
        k = smooth((ankle[1] + 0.35 - p[:, 2]) / 0.6)[:, None]
        limb = limb * (1 - k) + paw * k
        if name == "front_near":
            limb[:, 1] += st.get("paw_in", 0.0) * smooth((hip[1] - p[:, 2]) / 2.5)
        out += limb * weight[:, None]

    chain_points, frames, angle = [sit_xz(TAIL[0], sit) + (0, bob + st["crouch"] * 0.25 - 1.55 * lie)], [], 0.0
    for k in range(len(TAIL) - 1):
        angle += st["tail_amp"] * (1 - 0.8 * curl_up) * math.sin(st["tail_phase"] - k * 0.85) \
            + math.radians((36, 30, 24, 16, 6)[k]) * curl_up
        c, s = math.cos(angle), math.sin(angle)
        step = TAIL[k + 1] - TAIL[k]
        chain_points.append(chain_points[k] + np.array((c * step[0] - s * step[1], s * step[0] + c * step[1])))
        frames.append(angle)
    owned = np.nonzero(skin.tail > 0.001)[0]
    moved = np.zeros((len(owned), 3))
    position = np.clip(skin.where[owned] - 0.5, 0, len(frames) - 1)
    for k in range(len(frames)):
        share = np.clip(1 - np.abs(position - k), 0, 1)
        moved += bone(p[owned], TAIL[k], chain_points[k], frames[k]) * share[:, None]
    w = skin.tail[owned][:, None]
    # sitting, the tail wraps round the near side towards the front paws
    along = np.clip(skin.where[owned] / 5, 0, 1) ** 1.6
    moved[:, 0] += 3.6 * curl_up * along
    moved[:, 1] -= 2.3 * curl_up * np.sin(np.clip(along * 1.6, 0, 1) * math.pi / 2)
    moved[:, 2] = np.maximum(moved[:, 2], 0.15 + 0.35 * curl_up) + st.get("tail_tap", 0.0) * along ** 3
    out[owned] = out[owned] * (1 - w) + moved * w

    delta = np.array(st["head"] @ HEAD_REST.inverted())
    turned = p @ delta[:3, :3].T + delta[:3, 3]
    w = skin.head[:, None]
    out = out * (1 - w) + turned * w
    out[:, 2] = np.maximum(out[:, 2], 0.1 * lie)
    return out


mesh_skin = Skin(rest_co)
flat_strands = rest_strands.reshape(-1, 3)
roots = np.repeat(rest_strands[:, 0], rest_strands.shape[1], axis=0)
hair_skin = Skin(roots)          # each strand moves with its root
hair_offset = flat_strands - roots
fur_object = bpy.data.objects["creature_fur"]
fur_object.parent = torso


# ---------- head ----------
head_pivot = empty("head_pivot", HEAD_AT, torso)
head_pivot.rotation_euler = (0, 0, HEAD_YAW)
head_pivot.scale = (HEAD_SCALE,) * 3


def surface(x, z, lift=0.0):
    hit = tree.ray_cast(Vector((float(x), -12, float(z))), Vector((0, 1, 0)))[0]
    return np.array((x, (hit.y if hit else -1.5) - lift, z), float)


def hair(name, strands, colors, width, material, parent):
    count, n = strands.shape[:2]
    curves = bpy.data.hair_curves.new(name)
    curves.add_curves([n] * count)
    curves.attributes["position"].data.foreach_set("vector", strands.astype(np.float32).ravel())
    radius = curves.attributes.get("radius") or curves.attributes.new("radius", "FLOAT", "POINT")
    radius.data.foreach_set("value", np.tile(np.linspace(width, width * 0.15, n), count).astype(np.float32))
    set_colors(curves, colors, "CURVE")
    curves.materials.append(material)
    obj = bpy.data.objects.new(name, curves)
    scene.collection.objects.link(obj)
    obj.parent = parent
    return obj


def mesh_object(name, verts, faces, material, colors=None):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(q) for q in verts], [], faces)
    mesh.update()
    for poly in mesh.polygons:
        poly.use_smooth = True
    mesh.materials.append(material)
    if colors is not None:
        set_colors(mesh, colors, "POINT")
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    obj.parent = head_pivot
    return obj


def curve(name, points, radii, material):
    data = bpy.data.curves.new(name, "CURVE")
    data.dimensions, data.bevel_depth, data.bevel_resolution = "3D", 1.0, 4
    data.use_fill_caps = True
    spline = data.splines.new("BEZIER")
    spline.bezier_points.add(len(points) - 1)
    for bp, co, r in zip(spline.bezier_points, points, radii):
        bp.co, bp.radius = tuple(co), r
        bp.handle_left_type = bp.handle_right_type = "AUTO"
    data.materials.append(material)
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    obj.parent = head_pivot
    return obj


EYE = surface_material("eye", 0.08, 0.12, coat=1.0, specular=0.5)
LINER = surface_material("liner", 0.5, 0.0, color=linear("2A170D"))
NOSE = surface_material("nose", 0.45, 0.18, color=linear("D9807A"), specular=0.3)
LIP = surface_material("lip", 0.5, 0.1, color=linear("8A4A3E"))
WHISKER = surface_material("whisker", 0.3, 0.55, color=linear("FFF8EC"))
GLINT = surface_material("glint", 0.2, 1.5, color=linear("FFFFFF"))


def eye_outline(side, t, v):
    edge = max(0.0, 1 - t * t)
    height = EYE_UP * edge ** 0.62 if v > 0 else EYE_LOW * edge ** 0.8
    return side * EYE_X + side * t * EYE_W, EYE_Z + v * height + t * EYE_W * SLANT


for side in (-1, 1):
    nu, nv = 110, 90
    verts, colors, faces = [], [], []
    for j in range(nv + 1):
        for i in range(nu + 1):
            t, v = i / nu * 2 - 1, j / nv * 2 - 1
            x, z = eye_outline(side, t, v)
            dx, dz = x - side * EYE_X, z - EYE_Z
            dome = 0.04 + 0.22 * max(0.0, 1 - t * t) ** 0.7 * max(0.0, 1 - v * v) ** 0.7
            verts.append(surface(x, z, dome))
            r = math.hypot(dx / 0.56, dz / 0.57)
            angle = math.atan2(dz, dx)
            streak = 1 + 0.35 * noise.noise(Vector((math.cos(angle) * 15, math.sin(angle) * 15, r * 3)))
            if math.hypot(dx / 0.23, dz / 0.30) < 1:
                color = linear("0A0D07")
            elif r > 0.94:
                color = linear("33301A")
            else:
                inner, outer = linear("B9A257"), linear("7D8A4C")
                k = min(1.0, max(0.0, (r - 0.42) / 0.36))
                color = (inner * (1 - k) + outer * k) * streak
                color *= 1.0 - 0.5 * max(0.0, r - 0.75) / 0.25
            colors.append(color * (1.0 - 0.6 * max(0.0, v - 0.1)))
    for j in range(nv):
        for i in range(nu):
            a = j * (nu + 1) + i
            quad = (a, a + 1, a + nu + 2, a + nu + 1)
            faces.append(quad if side > 0 else quad[::-1])
    mesh_object("eye", verts, faces, EYE, np.array(colors))
    for v, widths, name in ((1, (0.022, 0.050, 0.030), "lid_top"), (-1, (0.022, 0.020, 0.022), "lid_low")):
        line, radii = [], []
        for i in range(33):
            t = i / 32 * 2 - 1
            line.append(surface(*eye_outline(side, t, v * 1.02), 0.07))
            radii.append(widths[1] + (widths[0 if t < 0 else 2] - widths[1]) * t * t)
        curve(name, line, radii, LINER)
    for t, step, width in ((-1.0, (-0.10, -0.24), 0.030), (1.0, (0.13, 0.03), 0.028)):
        x, z = eye_outline(side, t, 0)
        curve("corner", [surface(x, z, 0.07), surface(x + side * step[0], z + step[1], 0.05)],
              [width, 0.004], LINER)
    glint = ellipsoid((0, 0, 0), (0.065, 0.02, 0.055))
    glint.parent = head_pivot
    glint.location = surface(side * EYE_X - 0.14, EYE_Z + 0.11, 0.30)
    glint.data.materials.append(GLINT)

# nose leather: a rounded triangle moulded onto the muzzle
outline = [(-0.36, 0.13), (-0.18, 0.19), (0.0, 0.17), (0.18, 0.19), (0.36, 0.13),
           (0.23, -0.05), (0.07, -0.21), (-0.07, -0.21), (-0.23, -0.05)]
verts, faces = [], []
rings = ((1.0, 0.02), (0.90, 0.13), (0.55, 0.19), (0.05, 0.20))
for shrink, lift in rings:
    verts += [surface(x * shrink, NOSE_Z + z * shrink, lift) for x, z in outline]
n = len(outline)
for r in range(len(rings) - 1):
    for i in range(n):
        a, b = r * n + i, r * n + (i + 1) % n
        faces.append((a, b, b + n, a + n))
faces.append(tuple(range((len(rings) - 1) * n, len(rings) * n)))
mesh_object("nose", verts, faces, NOSE)
for side in (-1, 1):
    curve("nostril", [surface(side * 0.30, NOSE_Z + 0.09, 0.17), surface(side * 0.21, NOSE_Z + 0.03, 0.22),
                      surface(side * 0.15, NOSE_Z + 0.08, 0.20)], [0.012, 0.035, 0.008], LIP)

curve("philtrum", [surface(0, NOSE_Z - 0.20, 0.12), surface(0, NOSE_Z - 0.50, 0.13)], [0.022, 0.020], LIP)
for side in (-1, 1):
    curve("mouth", [surface(0, NOSE_Z - 0.50, 0.13), surface(side * 0.20, NOSE_Z - 0.61, 0.11),
                    surface(side * 0.44, NOSE_Z - 0.70, 0.08)], [0.024, 0.022, 0.004], LIP)
    for i in range(12):
        row = i % 4
        base = surface(side * (0.45 + 0.13 * (i // 4)), NOSE_Z - 0.20 - row * 0.14, 0.05)
        reach = 1.6 + rng.random() * 0.9
        drop = 0.25 - row * 0.42 + rng.normal(0, 0.12)
        mid = base + np.array((side * reach * 0.55, -0.55, drop * 0.45))
        tip = base + np.array((side * reach, -0.10, drop - 0.40))
        curve("whisker", [base, mid, tip], [0.0055, 0.0035, 0.0004], WHISKER)


def ear(side):
    base = np.array((side * 2.15, 0.05, 2.25))
    up = np.array((side * 0.55, -0.05, 0.83))
    up /= np.linalg.norm(up)
    across = np.cross((0, 1, 0), up)
    across /= np.linalg.norm(across)
    forward = np.cross(across, up)
    if forward[1] > 0:
        forward = -forward
    tall, half_width = 1.55, 1.02
    pink = linear("D8948A")

    def local(p):
        rel = p - base
        return rel @ across / half_width, rel @ up / tall

    for name, shift, inside in (("ear_in", 0.05, True), ("ear_out", -0.42, False)):
        nu, nv = 34, 34
        verts, faces = [], []
        for j in range(nv + 1):
            for i in range(nu + 1):
                u, v = i / nu * 2 - 1, j / nv
                half = half_width * (1 - v ** 1.8) + 0.10
                bulge = shift if inside else shift * (1 - u * u) * (1 - v)
                verts.append(base + across * u * half + up * v * tall +
                             forward * ((u * u - 0.45) * 0.34 + bulge))
        for j in range(nv):
            for i in range(nu):
                a = j * (nu + 1) + i
                quad = (a, a + 1, a + nu + 2, a + nu + 1)
                faces.append(quad if inside else quad[::-1])

        def color_at(p, inside=inside):
            u, v = local(p)
            gold = mix(np.tile(SIDE, (len(p), 1)), BACK, v)
            if not inside:
                return gold
            rim = np.clip((np.abs(u) / (1.05 - np.clip(v, 0, 1) ** 1.8 + 1e-3) - 0.60) * 3.5 + (v - 0.8) * 5, 0, 1)
            return mix(mix(np.tile(pink, (len(p), 1)), PALE, 0.6 - v), gold, rim)

        obj = mesh_object(f"{name}{side}", verts, faces, FUR, color_at(np.array(verts)) * 0.95)
        mesh = obj.data
        mesh.calc_loop_triangles()
        co = np.array(verts)
        tris = np.array([t.vertices for t in mesh.loop_triangles])
        a, b, c = co[tris[:, 0]], co[tris[:, 1]], co[tris[:, 2]]
        normal = np.cross(b - a, c - a)
        area = np.linalg.norm(normal, axis=1)
        count = 9000
        pick = rng.choice(len(tris), count, p=area / area.sum())
        u, v = rng.random(count), rng.random(count)
        over = u + v > 1
        u[over], v[over] = 1 - u[over], 1 - v[over]
        p = a[pick] * (1 - u - v)[:, None] + b[pick] * u[:, None] + c[pick] * v[:, None]
        nrm = normal[pick] / area[pick][:, None]
        eu, ev = local(p)
        length = np.full(count, 0.16)
        colors = color_at(p)
        direction = np.tile(up, (count, 1)) + nrm * 0.35 + rng.normal(0, 0.18, (count, 3))
        if inside:
            edge = np.abs(eu) / (1.05 - np.clip(ev, 0, 1) ** 1.8 + 1e-3)
            length = np.where(edge > 0.66, 0.17, 0.03)
            tuft = (eu * side < 0.15) & (ev < 0.6) & (rng.random(count) < 0.05)
            length = np.where(tuft, rng.uniform(0.4, 0.85, count), length)
            colors[tuft] = linear("FFF1DF")
            direction[tuft] = (up * 0.7 + across * side * 0.6 + forward * 0.25) + rng.normal(0, 0.16, (tuft.sum(), 3))
        strands = np.stack([p + direction * (length * t)[:, None] for t in np.linspace(0, 1, 4)], 1)
        hair(f"{name}_fur{side}", strands, colors, 0.0065, FUR, head_pivot)


EARS = []
for side in (-1, 1):
    before = set(scene.collection.objects)
    ear(side)
    base = Vector((side * 2.15, 0.05, 2.25))
    holder = empty(f"ear_pivot{side}", base, head_pivot)
    for obj in set(scene.collection.objects) - before - {holder}:
        obj.parent = holder
        obj.location = -base
    EARS.append(holder)

# eyelids that close for a blink
LIDS = []
for side in (-1, 1):
    nu, nv = 40, 16
    faces = []
    for j in range(nv):
        for i in range(nu):
            a = j * (nu + 1) + i
            quad = (a, a + 1, a + nu + 2, a + nu + 1)
            faces.append(quad[::-1] if side > 0 else quad)
    obj = mesh_object(f"blink{side}", [(0, 0, 0)] * ((nu + 1) * (nv + 1)), faces, FUR,
                      np.ones((( nu + 1) * (nv + 1), 3)))
    LIDS.append((obj, side, nu, nv))


CLOSED = []
for side in (-1, 1):
    line = [surface(*eye_outline(side, t, -0.55 * (1 - t * t) - 0.05), 0.37) for t in np.linspace(-1, 1, 17)]
    CLOSED.append(curve("closed_lid", line, [0.012 + 0.026 * (1 - t * t) for t in np.linspace(-1, 1, 17)], LINER))


LID_FUR = []
for side in (-1, 1):
    count = 2600
    a, r = rng.uniform(0, 2 * math.pi, count), np.sqrt(rng.random(count))
    xs = side * EYE_X + np.cos(a) * r * EYE_W * 1.3
    zs = EYE_Z + np.sin(a) * r * EYE_UP * 1.5 + (xs - side * EYE_X) * side * SLANT
    roots = np.array([surface(x, z, 0.34 if ((x - side * EYE_X) / EYE_W) ** 2 + ((z - EYE_Z) / EYE_UP) ** 2 < 1 else 0.10)
                      for x, z in zip(xs, zs)])
    step = np.stack([np.cos(a) * 0.5 + side * 0.3, np.full(count, -0.15), np.sin(a) * 0.3 - 0.35], 1)
    step = step * rng.uniform(0.08, 0.17, count)[:, None]
    strands = np.stack([roots + step * k for k in np.linspace(0, 1, 4)], 1)
    LID_FUR.append(hair(f"lid_fur{side}", strands, head_color(roots) * rng.uniform(0.9, 1.08, (count, 1)),
                        0.0075, FUR, head_pivot))

OPEN_EYE = [o for o in scene.collection.objects
            if o.name.split(".")[0] in ("eye", "lid_top", "lid_low", "corner")
            or (o.parent == head_pivot and o.data and o.data.materials and o.data.materials[0] == GLINT)]


def blink(amount):
    for obj in OPEN_EYE:
        obj.hide_render = amount >= 0.9
    for obj in LID_FUR:
        obj.hide_render = amount < 0.9
    for line in CLOSED:
        line.hide_render = amount < 0.9
    for obj, side, nu, nv in LIDS:
        obj.hide_render = amount < 0.05
        points = []
        for j in range(nv + 1):
            for i in range(nu + 1):
                t = i / nu * 2 - 1
                v = 1.12 - (j / nv) * 2.24 * amount
                x, z = eye_outline(side, max(-1, min(1, t * 1.05)), v)
                points.append(surface(x, z, 0.33))
        points = np.array(points)
        obj.data.vertices.foreach_set("co", points.astype(np.float32).ravel())
        obj.data.attributes["Col"].data.foreach_set(
            "color", np.c_[head_color(points) * 0.92, np.ones(len(points))].astype(np.float32).ravel())
        obj.data.update()


# ---------- the toy ----------
BALL_R = 0.72
ball = empty("ball", (30, -1.2, BALL_R))
yarn = surface_material("yarn", 0.8, 0.12, color=linear("4FA9C9"))
bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=BALL_R)
toy_parts = [bpy.context.object]
for i in range(11):
    bpy.ops.mesh.primitive_torus_add(major_radius=BALL_R * 0.99, minor_radius=0.045,
                                     rotation=(i * 0.7, i * 1.3, i * 0.4))
    toy_parts.append(bpy.context.object)
for part in toy_parts:
    part.data.materials.append(yarn)
    part.parent = ball


def show_ball(visible, x=30.0, hop=0.0):
    for part in toy_parts:
        part.hide_render = not visible
    ball.location = (x, -1.2, BALL_R + hop)
    ball.rotation_euler.y = x / BALL_R


# ---------- animation ----------
def ramp(f, a, b):
    k = min(1.0, max(0.0, (f - a) / (b - a)))
    return k * k * (3 - 2 * k)


def keys(f, table):
    """Smooth interpolation through (frame, value...) keys."""
    if f <= table[0][0]:
        return np.array(table[0][1:], float)
    for a, b in zip(table, table[1:]):
        if f <= b[0]:
            k = ramp(f, a[0], b[0])
            return np.array(a[1:], float) * (1 - k) + np.array(b[1:], float) * k
    return np.array(table[-1][1:], float)


def apply(st):
    creature.data.vertices.foreach_set("co", pose(mesh_skin, st).astype(np.float32).ravel())
    creature.data.update()
    moved = pose(hair_skin, st)
    offset = hair_offset.copy()
    offset[:, 0] += hair_offset[:, 2] * st["fur_lag"]      # fur trails behind the movement
    fur_object.data.attributes["position"].data.foreach_set("vector", (moved + offset).astype(np.float32).ravel())
    fur_object.data.update_tag()
    head = st["head"]
    head_pivot.location = head.translation
    head_pivot.rotation_euler = head.to_euler("XYZ")
    for holder, twitch in zip(EARS, st["ears"]):
        holder.rotation_euler.y = math.radians(twitch) * (1 if holder.location.x > 0 else -1)
    blink(st["blink"])


BLINKS = {0: 0.55, 1: 1.0, 2: 1.0, 3: 0.5}


def gait_paws(t, amount):
    return [tuple(amount * v for v in paw_path((t + leg[5]) % 1.0)) for leg in LEGS]


def walk_state(frame, frames=36):
    t = (frame - 1) / frames
    bob = 0.09 * math.sin(4 * math.pi * t)
    head = head_matrix((0.05 * math.sin(4 * math.pi * t - 2.0), bob + 0.08 * math.sin(4 * math.pi * t - 1.1)),
                       math.radians(2.0 * math.sin(4 * math.pi * t - 1.6)), 0.0,
                       math.radians(2.5 * math.sin(2 * math.pi * t - 0.5)))
    twitch = [12 * math.sin(math.pi * ((frame - start) % frames) / 6) if (frame - start) % frames < 6 else 0
              for start in (6, 27)]
    return dict(time=t, gait=1.0, bob=bob, crouch=0.0, wiggle=0.0, paws=gait_paws(t, 1.0), head=head,
                tail_amp=math.radians(6.5), tail_phase=2 * math.pi * t, ears=twitch,
                blink=BLINKS.get(frame - 20, 0.0), fur_lag=0.10 * math.sin(4 * math.pi * t - 0.8))


# walk up to the ball, crouch, wiggle, tap it, then swat it away
PLAY_FRAMES = 100
SPEED = STRIDE / DUTY / 36          # ground covered per frame while walking
amounts = [1 - ramp(f, 22, 36) for f in range(1, PLAY_FRAMES + 1)]
times = np.concatenate([[0], np.cumsum(amounts[1:]) / 36])
travel = np.cumsum(amounts) * SPEED
NEAR = 3.35                          # where the ball waits for the paw


def play_state(f):
    i = f - 1
    amount = amounts[i]
    t = float(times[i]) % 1.0
    bob = 0.09 * math.sin(4 * math.pi * t) * amount
    crouch = keys(f, [(24, 0), (38, 0.55), (68, 0.55), (84, 0.15), (100, 0.05)])[0]
    paws = gait_paws(t, amount)
    # near front paw: (frame, forward, up, curl)
    swat = keys(f, [(42, 0, 0, 0), (50, 0.95, 1.85, -0.8), (53, 1.05, 2.0, -0.9), (57, 1.25, 0.55, 0.25),
                    (61, 1.0, 1.5, -0.6), (65, 0.7, 2.45, -1.2), (68, 0.75, 2.55, -1.3), (71, 1.75, 0.55, 0.45),
                    (75, 1.55, 0.35, 0.2), (85, 0, 0, 0)])
    if f >= 42:
        paws[1] = tuple(swat)
    # head: (frame, forward, down, nod, turn)
    look = keys(f, [(24, 0, 0, 0, 0), (38, 0.25, -0.25, 17, 0), (55, 0.3, -0.3, 19, 0), (68, 0.15, -0.2, 14, -3),
                    (71, 0.4, -0.35, 20, 0), (80, 0.25, -0.1, 4, 9), (92, 0.05, 0, -3, -2), (100, 0, 0, 0, 0)])
    head = head_matrix((look[0], bob + look[1] - crouch), math.radians(look[2]), 0.0, math.radians(look[3]))
    wiggle = 0.22 * math.sin(f * 1.7) * ramp(f, 37, 40) * (1 - ramp(f, 45, 49))
    tail_amp = math.radians(keys(f, [(22, 6.5), (36, 3.5), (40, 9), (70, 9), (78, 12), (100, 6)])[0])
    tail_phase = 2 * math.pi * (f / 36 + max(0, f - 36) / 40)
    ears = [keys(f, [(28, 0), (36, -9), (70, -9), (76, 10), (86, 0)])[0]] * 2
    jolt = 0.0 if f < 71 else 0.10 * math.sin((f - 71) * 0.9) * math.exp(-(f - 71) / 6)
    return dict(time=(f - 1) / 36, gait=amount, bob=bob, crouch=crouch, wiggle=wiggle, paws=paws, head=head,
                tail_amp=tail_amp, tail_phase=tail_phase, ears=ears,
                blink=BLINKS.get(f - 90, 0.0), fur_lag=0.10 * math.sin(4 * math.pi * t - 0.8) * amount + jolt)


def play_ball(f):
    if f < 56:
        show_ball(True, NEAR + float(travel[-1] - travel[f - 1]))
    elif f < 71:                      # a gentle tap: it rolls a little and comes back
        show_ball(True, NEAR + 0.55 * math.sin(math.pi * min(1.0, (f - 56) / 12)))
    else:                             # the big swat
        k = f - 71
        x = NEAR + 9.0 * (1 - math.exp(-k / 11))
        show_ball(True, x, abs(math.sin(k * 0.33)) * 1.5 * math.exp(-k / 8))


CENTRE = Vector((-2.2, 0.0, 0.0))
SIT_FRAMES = 132


def face(angle):
    """Turn the whole cat about its own middle; -90 degrees faces the viewer."""
    turn = Matrix.Rotation(angle, 4, "Z")
    root.rotation_euler.z = angle
    root.location = CENTRE - turn @ CENTRE


def sit_state(f):
    amount = 1 - ramp(f, 10, 20)
    t = min(f, 20) / 36
    turn = ramp(f, 30, 56)
    stepping = ramp(f, 28, 34) * (1 - ramp(f, 52, 58))
    sit = ramp(f, 58, 76)
    paws = gait_paws(t, amount)
    if stepping > 0:                      # little steps on the spot while turning round
        for i, leg in enumerate(LEGS):
            u = (f / 13 + leg[5]) % 1.0
            lift = math.sin(math.pi * (u / 0.4)) if u < 0.4 else 0.0
            paws[i] = (paws[i][0], 0.55 * lift * stepping, -0.5 * lift * stepping)
    lick = keys(f, [(84, 0), (94, 1), (118, 1), (128, 0)])[0]
    stroke = math.sin((f - 94) * 0.75) if 94 <= f <= 118 else 0.0
    rest = [(paws[0][0] + 1.0 * sit, paws[0][1], paws[0][2]), (paws[1][0] - 0.55 * sit, paws[1][1], paws[1][2]),
            (paws[2][0] + 1.0 * sit, paws[2][1], paws[2][2]), (paws[3][0] - 0.55 * sit, paws[3][1], paws[3][2])]
    up = (1.75, 3.30 + 0.22 * stroke, -1.6 - 0.3 * stroke)
    rest[1] = tuple(rest[1][k] * (1 - lick) + up[k] * lick for k in range(3))
    bob = 0.09 * math.sin(4 * math.pi * t) * amount + 0.03 * math.sin(f / 9)
    move = (sit_xz((HEAD_AT.x, HEAD_AT.z), sit) - np.array((HEAD_AT.x, HEAD_AT.z)))
    # head turn, relative to its walking angle: looks at the viewer first, then the body follows
    look = keys(f, [(20, 0), (28, -46), (32, -46), (56, 40), (132, 40)])[0]
    nod = keys(f, [(84, 0), (94, 30), (118, 30), (128, 0)])[0] + 5 * stroke * lick
    tilt = keys(f, [(74, 0), (80, 12), (86, 0), (94, -9), (118, -9), (128, 0), (132, 0)])[0]
    head = head_matrix((float(move[0]) + 0.35 * lick, float(move[1]) + bob - 0.65 * lick),
                       math.radians(nod), math.radians(tilt), math.radians(look))
    blink = BLINKS.get(f - 82, 0.0) or BLINKS.get(f - 126, 0.0)
    if 101 <= f <= 115:
        blink = 1.0                       # eyes shut in contentment while licking
    ears = [keys(f, [(22, 0), (26, -10), (40, 0), (132, 0)])[0]] * 2
    return dict(time=f / 36, gait=amount, bob=bob, crouch=0.0, wiggle=0.0, paws=rest, head=head, sit=sit,
                paw_in=0.55 * lick, tail_amp=math.radians(6), tail_phase=2 * math.pi * f / 40,
                tail_tap=0.45 * max(0.0, math.sin(f / 5)) * ramp(f, 76, 84), ears=ears, blink=blink,
                fur_lag=0.08 * math.sin(4 * math.pi * t) * amount), math.radians(-90) * turn


SLEEP_FRAMES, WAKE_FRAMES = 48, 24


def lying_state(f, lie, eyes_shut):
    """lie: 1 asleep, 0 standing. f runs through one slow breath."""
    t = f / (SLEEP_FRAMES * 2)
    breath = math.sin(4 * math.pi * t)
    paws = [(1.0 * lie, 0.0, 0.0), (1.7 * lie, 0.0, 0.0), (1.0 * lie, 0.0, 0.0), (1.7 * lie, 0.0, 0.0)]
    head = head_matrix((0.25 * lie, -3.0 * lie + 0.07 * breath * lie), math.radians(9 * lie),
                       math.radians(10 * lie), math.radians(-34 * lie))
    twitch = 9 * math.sin(math.pi * (f - 30) / 5) if 30 <= f < 35 else 0.0
    return dict(time=t, gait=0.0, bob=0.0, crouch=0.0, wiggle=0.0, paws=paws, head=head, lie=lie,
                tail_amp=math.radians(1.2), tail_phase=4 * math.pi * t, ears=[twitch, 0.0],
                blink=1.0 if eyes_shut else 0.0, fur_lag=0.0)


# ---------- studio ----------
world = bpy.data.worlds.new("world")
world.use_nodes = True
background = world.node_tree.nodes["Background"]
background.inputs["Color"].default_value = (1.0, 0.93, 0.84, 1)
background.inputs["Strength"].default_value = 0.55
scene.world = world
sun = bpy.data.lights.new("sun", "SUN")
sun.energy, sun.angle, sun.color = 2.2, math.radians(30), (1.0, 0.95, 0.88)
lamp = bpy.data.objects.new("sun", sun)
scene.collection.objects.link(lamp)
lamp.rotation_euler = (math.radians(48), math.radians(-28), 0)

fill = bpy.data.lights.new("fill", "SUN")
fill.energy, fill.angle, fill.color = 0.45, math.radians(60), (1.0, 0.96, 0.92)
fill_lamp = bpy.data.objects.new("fill", fill)
scene.collection.objects.link(fill_lamp)
fill_lamp.rotation_euler = (math.radians(100), math.radians(20), 0)

camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
scene.collection.objects.link(camera)
scene.camera = camera
camera.data.type = "ORTHO"
camera.data.ortho_scale = 14.4
camera.location = (-2.1, -40, 4.9)
camera.rotation_euler = (math.radians(90), 0, 0)

scene.render.engine = "CYCLES"
prefs = bpy.context.preferences.addons["cycles"].preferences
prefs.compute_device_type = "OPTIX"
prefs.get_devices()
for device in prefs.devices:
    device.use = device.type == "OPTIX"
scene.cycles.device = "GPU"
scene.cycles.samples = 48
scene.cycles.use_denoising = True
scene.cycles.transparent_max_bounces = 32
scene.cycles_curves.shape = "RIBBONS"
scene.render.film_transparent = True
scene.render.resolution_x, scene.render.resolution_y = 960, 720
scene.view_settings.view_transform = "Standard"

def render(folder, frame):
    scene.render.filepath = os.path.join(OUT, folder, f"{folder}_{frame:03d}.png")
    bpy.ops.render.render(write_still=True)


if SLEEP:
    def shot(folder, frame):
        scene.render.filepath = os.path.join(OUT, folder, f"{folder}_{frame:03d}.png")
        bpy.ops.render.render(write_still=True)

    show_ball(False)
    for frame in ([1] if TEST else range(1, SLEEP_FRAMES + 1)):
        apply(lying_state(frame, 1.0, True))
        shot("sleep", frame)
    # frame 1 is asleep, the last frame is up on its feet; played backwards it lies down
    for frame in ([12, 24] if TEST else range(1, WAKE_FRAMES + 1)):
        k = ramp(frame, 1, WAKE_FRAMES)
        apply(lying_state(0, 1.0 - k, frame < 6))
        shot("wake", frame)
elif SIT:
    def shot(name):
        scene.render.filepath = os.path.join(OUT, "sit", name)
        bpy.ops.render.render(write_still=True)

    show_ball(False)
    for frame in ([1, 44, 80, 104] if TEST else range(1, SIT_FRAMES + 1)):
        state, angle = sit_state(frame)
        face(angle)
        apply(state)
        shot(f"sit_{frame:03d}.png")
    state, _ = sit_state(80)
    apply(state)
    for k, degrees in enumerate((-90, -45, 0, 90, 180)):
        face(math.radians(degrees))
        shot(f"around_{k}.png")
    face(0)
else:
    show_ball(False)
    for frame in ([10] if TEST else range(1, 37)):
        apply(walk_state(frame))
        render("walk", frame)

    # the play clip is wider, so the ball has room to roll away (same pixels per unit)
    scene.render.resolution_x = 1280
    camera.data.ortho_scale = 19.2
    camera.location.x = 0.3
    for frame in ([52, 71, 82] if TEST else range(1, PLAY_FRAMES + 1)):
        apply(play_state(frame))
        play_ball(frame)
        render("play", frame)

    show_ball(False)
    apply(walk_state(1))
if not TEST and not SIT and not SLEEP:
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "nong-meow-walk.blend"), compress=True)
