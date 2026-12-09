"""Step 4 - check the cleaned model against the concept sheet: clay renders from front, back, right, left, 3/4,
plus head and feet close-ups.

  D:\\Blender\\blender.exe -b --factory-startup --python render_check.py -- --in <model.blend|.glb> --out <dir>
      [--name <prefix>] [--object <mesh name>] [--keep-materials]

Writes <out>/<prefix>_{front,back,right,left,threequarter,head,feet}.png. Compare each with the same view on
the sheet; if the model faces backwards, re-run cleanup with --flip.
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
os.makedirs(out, exist_ok=True)
for o in [o for o in bpy.context.scene.objects if o.type not in ("MESH", "ARMATURE")]:
    bpy.data.objects.remove(o)
if not a.get("keep-materials"):
    clay = rc.clay_material()
    for o in meshes:
        o.data.materials.clear()
        o.data.materials.append(clay)

lo, hi = rc.bounds(meshes)
size, center = hi - lo, (lo + hi) / 2
rc.clay_scene()
rc.add_lights(center, max(size))
cam = rc.camera()
dist = max(size) * 2.3
shots = {
    "front": 0, "right": -90, "back": 180, "left": 90, "threequarter": -35,
}
for label, ang in shots.items():
    r = math.radians(ang)
    cam.location = center + Vector((math.sin(r) * dist, -math.cos(r) * dist, size.z * 0.12))
    rc.look_at(cam, center)
    rc.render(os.path.join(out, f"{prefix}_{label}.png"))
# close-ups: head (top 22%) and feet (bottom 15%), from the front 3/4
for label, z0, z1 in (("head", 0.78, 1.0), ("feet", 0.0, 0.15)):
    c = Vector((center.x, center.y, lo.z + size.z * (z0 + z1) / 2))
    span = max(size.z * (z1 - z0) * 1.5, 2.0)  # frame the band itself, not the whole body
    r = math.radians(-30)
    cam.location = c + Vector((math.sin(r) * span * 3.0, -math.cos(r) * span * 3.0, span * 0.3))
    rc.look_at(cam, c)
    rc.render(os.path.join(out, f"{prefix}_{label}.png"))
tris = sum(rc.tri_count(o) for o in meshes)
print(f"[check] {len(meshes)} mesh(es), {tris} tris, size {size.x:.2f} x {size.y:.2f} x {size.z:.2f} studs")
