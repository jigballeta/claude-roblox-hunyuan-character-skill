"""Step 5 - measure: orthographic views with a labelled stud grid, so joint and part positions can be read off
the render (the blender-creature skill's ortho_views + grid_overlay, done in one Blender pass, no Pillow).

  D:\\Blender\\blender.exe -b --factory-startup --python measure_grid.py -- --in <model.blend|.glb> --out <dir>
      [--name <prefix>] [--views front,right,back,left] [--zoom zmin,zmax] [--step 0.5] [--xray]

Grid: a line every --step studs, a label every 1 stud (X/Y across, Z up). --zoom renders only that height band
(e.g. --zoom 3,5 for the hands). --xray shows hidden geometry (and the bones, if the file has an armature).
Writes <out>/<prefix>_grid_<view>[_z<zmin>-<zmax>].png.
"""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402

import rbx_common as rc  # noqa: E402

a = rc.args()
meshes = rc.load(a["in"], a.get("object"))
out = a.get("out", os.path.dirname(os.path.abspath(a["in"])))
prefix = a.get("name", os.path.splitext(os.path.basename(a["in"]))[0])
views = a.get("views", "front,right").split(",")
step = float(a.get("step", 0.5))
os.makedirs(out, exist_ok=True)
for o in [o for o in bpy.context.scene.objects if o.type not in ("MESH", "ARMATURE")]:
    bpy.data.objects.remove(o)

lo, hi = rc.bounds(meshes)
z0, z1 = (float(v) for v in a["zoom"].split(",")) if "zoom" in a else (lo.z, hi.z)
for o in meshes:
    o.color = (0.72, 0.72, 0.75, 1)
rig = next((o for o in bpy.context.scene.objects if o.type == "ARMATURE"), None)
marks = []
if rig and a.get("xray"):
    for b in rig.data.bones:  # bones as red sticks with yellow joints
        h, t = rig.matrix_world @ b.head_local, rig.matrix_world @ b.tail_local
        bpy.ops.mesh.primitive_cylinder_add(radius=0.06, depth=max((t - h).length, 1e-3), location=(h + t) / 2)
        st = bpy.context.object
        st.rotation_euler = (t - h).to_track_quat("Z", "Y").to_euler()
        st.color = (1, 0.05, 0.05, 1)
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.12, location=h)
        bpy.context.object.color = (1, 0.8, 0.1, 1)
        marks += [st, bpy.context.object]

grid_mat = bpy.data.materials.new("_Grid")


def line(p0, p1, width, color):
    bpy.ops.mesh.primitive_cylinder_add(radius=width, depth=(p1 - p0).length, location=(p0 + p1) / 2, vertices=6)
    ob = bpy.context.object
    ob.rotation_euler = (p1 - p0).to_track_quat("Z", "Y").to_euler()
    ob.color = color
    return ob


def label(text, loc, facing, size):
    bpy.ops.object.text_add(location=loc)
    ob = bpy.context.object
    ob.data.body = text
    ob.data.size = size
    ob.data.align_x = "CENTER"
    ob.data.align_y = "CENTER"
    ob.color = (1, 1, 0.3, 1)
    # face the camera: text lies in local XY; turn its +Z toward the camera (facing = model -> camera)
    ob.rotation_euler = facing.to_track_quat("Z", "Y").to_euler()
    return ob


rc.clay_scene(res=(1100, 1100), workbench=True, xray=0.5 if a.get("xray") else 0.0)
bpy.context.scene.display.shading.color_type = "OBJECT"
span = max(hi.x - lo.x, hi.y - lo.y, z1 - z0) + 1.0
cam = rc.camera(ortho_scale=span * 1.08)
for view in views:
    d = rc.VIEWS[view]
    across = Vector((1, 0, 0)) if abs(d.y) > 0.5 else Vector((0, 1, 0))  # world axis running across the image
    a0 = (lo.x if across.x else lo.y) - 0.5
    a1 = (hi.x if across.x else hi.y) + 0.5
    # d points from the model toward the camera; the grid sits just in front of the model on the camera side
    depth = (lo.y - 0.6) if d.y < -0.5 else (hi.y + 0.6) if d.y > 0.5 else (lo.x - 0.6) if d.x < -0.5 else (hi.x + 0.6)

    def at(u, z):
        return Vector((u, depth, z)) if across.x else Vector((depth, u, z))

    objs = []
    n0, n1 = math.floor(a0 / step), math.ceil(a1 / step)
    for i in range(n0, n1 + 1):
        u = i * step
        major = abs(u - round(u)) < 1e-6
        objs.append(line(at(u, z0 - 0.3), at(u, z1 + 0.3), 0.012 if major else 0.005,
                         (0.2, 0.9, 1.0, 1) if major else (0.15, 0.4, 0.5, 1)))
        if major:
            objs.append(label(f"{u:g}", at(u, z0 - 0.55), d, 0.22))
    for j in range(math.floor(z0 / step), math.ceil(z1 / step) + 1):
        z = j * step
        major = abs(z - round(z)) < 1e-6
        objs.append(line(at(a0, z), at(a1, z), 0.012 if major else 0.005,
                         (0.2, 0.9, 1.0, 1) if major else (0.15, 0.4, 0.5, 1)))
        if major:
            objs.append(label(f"z{z:g}", at(a0 - 0.45, z), d, 0.22))
    axis = "x" if across.x else "y"
    objs.append(label(f"{view.upper()}  ({axis} across, z up, studs)", at((a0 + a1) / 2, z1 + 0.6), d, 0.3))
    mid = Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, (z0 + z1) / 2))
    cam.location = mid + d * 40
    rc.look_at(cam, mid)
    suffix = f"_z{z0:g}-{z1:g}" if "zoom" in a else ""
    rc.render(os.path.join(out, f"{prefix}_grid_{view}{suffix}.png"))
    for o in objs:
        bpy.data.objects.remove(o)
