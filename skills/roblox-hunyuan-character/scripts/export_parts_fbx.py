"""Step 12 - export the skinned character as ONE FBX with one MeshPart per part, all sharing the rig and origin.

  D:\\Blender\\blender.exe -b --factory-startup --python export_parts_fbx.py -- --rig <skinned.blend>
      --parts <parts.blend> --out <model.fbx> [--offset 0,0.4,0] [--save-blend <out.blend>] [--max-tris 20000]

* --rig: the skinned R15 file (armature + one skinned mesh), from the skin step.
* --parts: the project_parts output. Its labels are copied to the skinned mesh by nearest face centre, after
  moving the parts mesh by --offset (the skin step's own shift, e.g. +0.4 Y for the Collector).
* The skinned mesh is then split by part. Each piece keeps its vertex groups and Armature modifier, so the FBX
  holds N skinned meshes on one skeleton. Roblox imports that as one Model with a MeshPart per piece, each
  under the 20k-triangle cap, each nameable/texturable on its own.
* 1 Blender unit = 1 stud: FBX_SCALE_UNITS, forward Z / up Y, no leaf bones, deform bones only.
Fails (exit 1) if a part is over --max-tris or any vertex has no weights.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402
from mathutils.kdtree import KDTree  # noqa: E402

import rbx_common as rc  # noqa: E402

a = rc.args()
offset = Vector(tuple(float(v) for v in a.get("offset", "0,0,0").split(",")))
max_tris = int(a.get("max-tris", 20000))
bpy.ops.wm.open_mainfile(filepath=os.path.abspath(a["rig"]))
rig = next(o for o in bpy.context.scene.objects if o.type == "ARMATURE")
skinned = [o for o in bpy.context.scene.objects if o.type == "MESH" and o.find_armature() == rig]
if len(skinned) != 1:
    raise SystemExit(f"expected one skinned mesh on {rig.name}, found {[o.name for o in skinned]}")
ob = skinned[0]

# --- labels from the parts file
with bpy.data.libraries.load(os.path.abspath(a["parts"])) as (src, dst):
    dst.objects = list(src.objects)
part_obs = [o for o in dst.objects if o and o.type == "MESH"]
names, pts, labs = [], [], []
for s in part_obs:
    for m in s.data.materials:
        if m and m.name not in names:
            names.append(m.name)
for s in part_obs:
    for f in s.data.polygons:
        m = s.data.materials[f.material_index]
        pts.append(s.matrix_world @ f.center + offset)
        labs.append(names.index(m.name))
tree = KDTree(len(pts))
for i, q in enumerate(pts):
    tree.insert(q, i)
tree.balance()
mats = []
for n in names:
    src_mat = next(m for s in part_obs for m in s.data.materials if m and m.name == n)
    mats.append(src_mat)
keep_tex = any(n.type == "TEX_IMAGE" for m in ob.data.materials if m and m.use_nodes for n in m.node_tree.nodes)
old = ob.data.materials[0] if ob.data.materials else None
ob.data.materials.clear()
for m in mats:
    if keep_tex and old:  # painted mesh: every part keeps the shared baked texture, renamed per part
        c = old.copy()
        c.name = m.name
        c.diffuse_color = m.diffuse_color
        m = c
    ob.data.materials.append(m)
far = 0
for f in ob.data.polygons:
    _, idx, dist = tree.find(ob.matrix_world @ f.center)
    f.material_index = labs[idx]
    far += dist > 0.25
print(f"[export] labels copied to {len(ob.data.polygons)} faces ({far} matched farther than 0.25 studs)")

# --- split by part
bpy.ops.object.select_all(action="DESELECT")
ob.select_set(True)
bpy.context.view_layer.objects.active = ob
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.mesh.separate(type="MATERIAL")
bpy.ops.object.mode_set(mode="OBJECT")
pieces = [o for o in bpy.context.scene.objects if o.type == "MESH" and o.find_armature() == rig]
bad = []
for p in pieces:
    used = {f.material_index for f in p.data.polygons}
    mat = p.data.materials[used.pop()] if used else None
    p.name = p.data.name = mat.name if mat else p.name
    for i in reversed(range(len(p.data.materials))):  # one material slot per part
        if p.data.materials[i] != mat:
            p.data.materials.pop(index=i)
    tris = rc.tri_count(p)
    unweighted = sum(1 for v in p.data.vertices if not any(g.weight > 0 for g in v.groups))
    flag = ""
    if tris > max_tris:
        flag += f"  <-- over {max_tris}"
    if unweighted:
        flag += f"  <-- {unweighted} unweighted verts"
    if flag:
        bad.append(p.name)
    print(f"[export]   {p.name:24s} {tris:6d} tris  {len(p.data.vertices):6d} verts{flag}")

bpy.ops.object.select_all(action="DESELECT")
rig.select_set(True)
for p in pieces:
    p.select_set(True)
out = os.path.abspath(a["out"])
os.makedirs(os.path.dirname(out), exist_ok=True)
bpy.ops.export_scene.fbx(filepath=out, use_selection=True, apply_scale_options="FBX_SCALE_UNITS",
                         axis_forward="Z", axis_up="Y", add_leaf_bones=False, bake_anim=False,
                         path_mode="COPY", embed_textures=True, use_mesh_modifiers=False,
                         use_armature_deform_only=True)
print(f"[export] {len(pieces)} parts -> {out}")
if a.get("save-blend"):
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(a["save-blend"]))
if bad:
    print("[export] FAILED checks:", bad)
    sys.exit(1)
