"""Step 3 - raw Hunyuan mesh -> clean, Roblox-scaled single mesh.

  D:\\Blender\\blender.exe -b --factory-startup --python blender_cleanup.py -- --in <raw.glb> --name <Name>
      --height <studs> [--tris 18000] [--flip] [--weld 0.002] --out-blend <clean.blend> [--out-glb <clean.glb>]

* joins everything into one object in its own COL_<Name> collection, applies transforms
* front = -Y (pass --flip if the render check shows the back), origin at the floor centre, uniform scale to
  --height studs (1 Blender unit = 1 stud)
* welds duplicate verts, recalculates normals, decimates to --tris (Roblox: <= 20k tris per MeshPart; leave
  headroom, the part split does not add triangles), smooth shading by angle (40 deg)
* prints width slices (x / y extent every ~0.6 studs of height) to read the shoulders, hips, knees, hands from
* --out-glb: the cleaned mesh for Hunyuan3D-Paint on Colab (same shape and scale; glTF +Y up / +Z forward
  round-trips to Blender's -Y forward)
"""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bmesh  # noqa: E402
import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402

import rbx_common as rc  # noqa: E402

a = rc.args()
name = a.get("name", "Character")
height = float(a["height"])
tris = int(a.get("tris", 18000))
bpy.ops.wm.read_factory_settings(use_empty=True)
col = bpy.data.collections.new("COL_" + name)
bpy.context.scene.collection.children.link(col)
ext = os.path.splitext(a["in"])[1].lower()
if ext in (".glb", ".gltf"):
    bpy.ops.import_scene.gltf(filepath=os.path.abspath(a["in"]))
elif ext == ".obj":
    bpy.ops.wm.obj_import(filepath=os.path.abspath(a["in"]))
else:
    bpy.ops.import_scene.fbx(filepath=os.path.abspath(a["in"]))
meshes = [o for o in bpy.context.selected_objects if o.type == "MESH"]
for o in list(bpy.context.selected_objects):
    for c in o.users_collection:
        c.objects.unlink(o)
    col.objects.link(o)
bpy.ops.object.select_all(action="DESELECT")
for o in meshes:
    o.select_set(True)
bpy.context.view_layer.objects.active = meshes[0]
for o in meshes:  # unparent with transforms kept, so the join sees world positions
    if o.parent:
        mw = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = mw
if len(meshes) > 1:
    bpy.ops.object.join()
ob = bpy.context.view_layer.objects.active
ob.name = ob.data.name = name
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
for o in [o for o in bpy.data.objects if o is not ob]:
    bpy.data.objects.remove(o)
if a.get("flip"):
    ob.rotation_euler = (0, 0, math.pi)
    bpy.ops.object.transform_apply(rotation=True)

lo, hi = rc.bounds([ob])
ob.location = Vector((-(lo.x + hi.x) / 2, -(lo.y + hi.y) / 2, -lo.z))
bpy.ops.object.transform_apply(location=True)
s = height / (hi.z - lo.z)
ob.scale = (s, s, s)
bpy.ops.object.transform_apply(scale=True)

bm = bmesh.new()
bm.from_mesh(ob.data)
bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=float(a.get("weld", 0.002)))
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
bm.to_mesh(ob.data)
bm.free()
raw = rc.tri_count(ob)
dec = ob.modifiers.new("Decimate", "DECIMATE")
dec.ratio = min(1.0, tris / max(raw, 1))
dec.use_collapse_triangulate = True
bpy.ops.object.modifier_apply(modifier=dec.name)
bpy.ops.object.shade_smooth_by_angle(angle=math.radians(40))
lo, hi = rc.bounds([ob])
print(f"[clean] tris {raw} -> {rc.tri_count(ob)}; size {hi.x - lo.x:.2f} x {hi.y - lo.y:.2f} x {hi.z - lo.z:.2f} studs")
me = ob.data
for k in range(1, 18):
    z = height * k / 17
    xs = [v.co.x for v in me.vertices if abs(v.co.z - z) < height / 85]
    ys = [v.co.y for v in me.vertices if abs(v.co.z - z) < height / 85]
    if xs:
        print(f"[slice] z {z:5.2f}: x {min(xs):6.2f}..{max(xs):5.2f}  y {min(ys):6.2f}..{max(ys):5.2f}")
bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(a["out-blend"]))
if a.get("out-glb"):
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.ops.export_scene.gltf(filepath=os.path.abspath(a["out-glb"]), use_selection=True, export_format="GLB",
                              export_apply=True)
print("[clean] saved", os.path.abspath(a["out-blend"]))
