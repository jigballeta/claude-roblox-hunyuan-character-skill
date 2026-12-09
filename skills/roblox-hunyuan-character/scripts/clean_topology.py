"""Step 7 - per-part topology pass on the project_parts output, before skinning.

  D:\\Blender\\blender.exe -b --factory-startup --python clean_topology.py -- --in <parts.blend>
      --out-blend <parts_topo.blend> [--mode planar|quad] [--parts NameA,NameB] [--budget NameA=3000,...]
      [--angle 5]

* planar (default): Decimate (planar) per selected part - merges flat runs of triangles (crate planks, rims,
  boot soles) and leaves curved cloth alone. Safe for skinning; keeps the outline.
* quad: QuadriFlow remesh per selected part to a quad grid (target faces = --budget, else the part's current
  count / 2). Use for parts that must bend cleanly when rigged (sleeves, tabard). It rebuilds the surface, so
  UVs and painted textures on that part are lost: run it BEFORE the Colab paint, never after.
* Faces stay labelled: each part is split off, processed, given its material back and rejoined, so the
  part split survives. Prints tris per part before/after and the 20k-per-part check.

Skip this step when the cleaned mesh is already within budget and bends acceptably (the Collector did: the skin
step's deform check passed without it).
"""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402

import rbx_common as rc  # noqa: E402

a = rc.args()
mode = a.get("mode", "planar")
only = set(a["parts"].split(",")) if "parts" in a else None
budget = dict((kv.split("=")[0], int(kv.split("=")[1])) for kv in a.get("budget", "").split(",") if "=" in kv)
bpy.ops.wm.open_mainfile(filepath=os.path.abspath(a["in"]))
ob = next(o for o in bpy.context.scene.objects if o.type == "MESH")
bpy.ops.object.select_all(action="DESELECT")
ob.select_set(True)
bpy.context.view_layer.objects.active = ob
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.mesh.separate(type="MATERIAL")
bpy.ops.object.mode_set(mode="OBJECT")
pieces = [o for o in bpy.context.scene.objects if o.type == "MESH"]
for p in pieces:
    used = {f.material_index for f in p.data.polygons}
    mat = p.data.materials[used.pop()] if used else None
    pname = mat.name if mat else p.name
    before = rc.tri_count(p)
    if only is None or pname in only:
        bpy.ops.object.select_all(action="DESELECT")
        p.select_set(True)
        bpy.context.view_layer.objects.active = p
        if mode == "quad":
            target = budget.get(pname, max(200, before // 2))
            bpy.ops.object.quadriflow_remesh(target_faces=target, use_preserve_sharp=True, use_preserve_boundary=True)
            p.data.materials.clear()
            p.data.materials.append(mat)
        else:
            dec = p.modifiers.new("Planar", "DECIMATE")
            dec.decimate_type = "DISSOLVE"
            dec.angle_limit = math.radians(float(a.get("angle", 5)))
            bpy.ops.object.modifier_apply(modifier=dec.name)
            bpy.ops.object.mode_set(mode="EDIT")
            bpy.ops.mesh.select_all(action="SELECT")
            bpy.ops.mesh.quads_convert_to_tris(quad_method="BEAUTY", ngon_method="BEAUTY")
            bpy.ops.object.mode_set(mode="OBJECT")
    after = rc.tri_count(p)
    flag = "  <-- over 20k" if after > 20000 else ""
    print(f"[topo] {pname:24s} {before:6d} -> {after:6d} tris{flag}")
bpy.ops.object.select_all(action="DESELECT")
for p in pieces:
    p.select_set(True)
bpy.context.view_layer.objects.active = pieces[0]
bpy.ops.object.join()
joined = bpy.context.view_layer.objects.active
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.mesh.remove_doubles(threshold=0.0005)  # re-weld the seams the split opened
bpy.ops.object.mode_set(mode="OBJECT")
print(f"[topo] total {rc.tri_count(joined)} tris")
bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(a["out-blend"]))
