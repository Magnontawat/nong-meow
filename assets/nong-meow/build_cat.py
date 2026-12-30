"""Nong Meow as a photo relief: the cut-out photo pushed into 3D.

Run cutout.py first, then:
  blender --background --factory-startup --python build_cat.py
Writes nong-meow.blend, preview-front.png, preview-angle.png and frames/.
"""
import math
import os

import bpy
import numpy as np
from mathutils import Vector

OUT = os.path.dirname(os.path.abspath(__file__))
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

image = bpy.data.images.load(os.path.join(OUT, "cutout.png"))
width, height = image.size
depth = np.load(os.path.join(OUT, "depth.npy"))
alpha = np.array(image.pixels[:], dtype=np.float32).reshape(height, width, 4)[::-1, :, 3]
UNIT, STEP = 100.0, 4

xs = list(range(0, width, STEP)) + [width - 1]
ys = list(range(0, height, STEP)) + [height - 1]
index, verts, uvs, faces = {}, [], [], []


def vertex(i, j):
    if (i, j) not in index:
        px, py = xs[i], ys[j]
        index[i, j] = len(verts)
        verts.append(((px - width / 2) / UNIT, -float(depth[py, px]) / UNIT, (height - py) / UNIT))
        uvs.append((px / (width - 1), 1 - py / (height - 1)))
    return index[i, j]


for j in range(len(ys) - 1):
    for i in range(len(xs) - 1):
        if alpha[ys[j]:ys[j + 1] + 1, xs[i]:xs[i + 1] + 1].max() > 0.02:
            faces.append((vertex(i, j), vertex(i, j + 1), vertex(i + 1, j + 1), vertex(i + 1, j)))

mesh = bpy.data.meshes.new("cat")
mesh.from_pydata(verts, [], faces)
layer = mesh.uv_layers.new(name="UVMap")
for poly in mesh.polygons:
    poly.use_smooth = True
    for li in poly.loop_indices:
        layer.data[li].uv = uvs[mesh.loops[li].vertex_index]
cat = bpy.data.objects.new("cat", mesh)
scene.collection.objects.link(cat)

# the photo already carries its own light, so show it unlit and unchanged
mat = bpy.data.materials.new("photo")
mat.use_nodes = True
mat.surface_render_method = "BLENDED"
nodes, links = mat.node_tree.nodes, mat.node_tree.links
nodes.clear()
tex = nodes.new("ShaderNodeTexImage")
tex.image, tex.extension = image, "CLIP"
emit = nodes.new("ShaderNodeEmission")
clear = nodes.new("ShaderNodeBsdfTransparent")
blend = nodes.new("ShaderNodeMixShader")
output = nodes.new("ShaderNodeOutputMaterial")
links.new(tex.outputs["Color"], emit.inputs["Color"])
links.new(tex.outputs["Alpha"], blend.inputs["Fac"])
links.new(clear.outputs["BSDF"], blend.inputs[1])
links.new(emit.outputs["Emission"], blend.inputs[2])
links.new(blend.outputs["Shader"], output.inputs["Surface"])
mesh.materials.append(mat)
image.pack()

# idle shape keys: breathing and looking up
cat.shape_key_add(name="Basis")
breathe = cat.shape_key_add(name="breathe")
for k, v in enumerate(mesh.vertices):
    x, y, z = v.co
    chest = math.exp(-((x / 3.5) ** 2) - ((z - 2.6) / 2.4) ** 2)
    lift = min(1.0, z / 3.0)
    breathe.data[k].co = (x * (1 + 0.012 * chest), y - 0.10 * chest, z + 0.07 * lift)

camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
scene.collection.objects.link(camera)
scene.camera = camera
camera.data.lens = 200
target = Vector((0, -1.0, height / 2 / UNIT))
distance = (width / UNIT) * camera.data.lens / camera.data.sensor_width


def look(angle):
    a = math.radians(angle)
    camera.location = target + Vector((math.sin(a) * distance, -math.cos(a) * distance, 0))
    camera.rotation_euler = (target - camera.location).to_track_quat("-Z", "Y").to_euler()


scene.render.engine = "BLENDER_EEVEE"
scene.view_settings.view_transform = "Standard"
scene.render.film_transparent = True
scene.render.resolution_x, scene.render.resolution_y = width, height

for name, angle in (("front", 0), ("angle", 14)):
    look(angle)
    scene.render.filepath = os.path.join(OUT, f"preview-{name}.png")
    bpy.ops.render.render(write_still=True)

scene.render.resolution_percentage = 50
FRAMES = 36
for f in range(FRAMES):
    phase = 2 * math.pi * f / FRAMES
    breathe.value = (1 - math.cos(phase * 2)) / 2
    look(7 * math.sin(phase))
    scene.render.filepath = os.path.join(OUT, "frames", f"idle_{f:02d}.png")
    bpy.ops.render.render(write_still=True)

breathe.value = 0
look(0)
scene.render.resolution_percentage = 100
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "nong-meow.blend"), compress=True)
