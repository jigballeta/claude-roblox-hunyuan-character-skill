"""Step 6 - split the model into parts by projecting the concept sheet onto it.

  D:\\Blender\\blender.exe -b --factory-startup --python project_parts.py -- --in <clean.blend|.glb>
      --spec <parts.json> --out-blend <parts.blend> [--preview <dir>] [--object <mesh name>]
      [--labels-from <parts.blend>]   # copy part labels by nearest face (e.g. onto the Colab-painted mesh)

How it works:
* Each face is coloured by the turnaround view its normal points at (front / back / right / left), sampled in
  that view's crop of the sheet. The view's figure is found by its silhouette and stretched onto the model's
  projected bounds, so the sheet and the model do not need the exact same proportions.
* Rules are tried in order; the first that matches wins. A rule matches when the face centre is inside its
  `region` (studs, cleaned-model space) and, if it has a `color`, the sampled colour is within `tol` of it AND
  closer to it than to every `base_colors` entry. Colours are only trusted inside a rule's region, so lighting
  on the sheet cannot paint false patches elsewhere. Region-only rules place small parts by exact position.
* A majority filter over neighbouring faces removes speckles.
* Every part becomes a material slot named after the part. Name parts for what the game keys on
  (CURSED DESCENT's AssetLoader.applyEntityMaterials: "crimson" -> Neon, "void", "chain"/"boot"/"rim" ->
  CorrodedMetal, "crate" -> WoodPlanks, "skin" -> Concrete, anything else -> Fabric).

Spec (JSON):
  {"reference": "assets/reference/sheet.webp",
   "views": {"front": {"crop": [x0, y0, x1, y1]}, "back": {...}, "right": {...}, "left": {...}},  # px, top-left
   "base_colors": [[45, 43, 47]],
   "smooth_passes": 2,
   "parts": [{"name": "...", "region": {"x": [a, b], "ax": [a, b], "y": [a, b], "z": [a, b]},
              "color": [r, g, b], "tol": 70, "facing": [0, -1, 0, 0.3], "display": [r, g, b]}, ...]}
  The last part is the catch-all. "facing" keeps only faces whose normal points along that direction.
  "path": [[[x, z], ...], ...] + "radius": faces near hand-traced polylines read off the measure grid ([x, y, z]
  points pin depth too; "mirror_x" adds the mirrored copy). A line may be {"pts": [...], "mirror": false,
  "y": [lo, hi], "radius": r} to mirror it or not, keep it to the front/back, or widen it. "raised": min studs the face stands proud of the
  locally smoothed surface. path + raised places thin wrapped detail (chains, straps) the sheet is too coarse for.
  ax = |x| (both sides at once). "right" = the character's right side (-X) as on the sheet's RIGHT view.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bmesh  # noqa: E402
import bpy  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Vector  # noqa: E402
from mathutils.kdtree import KDTree  # noqa: E402

import rbx_common as rc  # noqa: E402

a = rc.args()
spec_path = os.path.abspath(a["spec"])
spec = json.load(open(spec_path, encoding="utf-8"))
root = os.getcwd()
meshes = rc.load(a["in"], a.get("object"))
if len(meshes) > 1:
    bpy.ops.object.select_all(action="DESELECT")
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.join()
ob = bpy.context.view_layer.objects.active if len(meshes) > 1 else meshes[0]
me = ob.data
mw = ob.matrix_world
parts = spec["parts"]
names = [p["name"] for p in parts]


def face_centres():
    return [mw @ f.center for f in me.polygons], [(mw.to_3x3() @ f.normal).normalized() for f in me.polygons]


def in_region(p, region):
    for axis, (lo, hi) in (region or {}).items():
        v = abs(p.x) if axis == "ax" else getattr(p, axis)
        if not lo <= v <= hi:
            return False
    return True


def load_views():
    path = spec["reference"]
    path = path if os.path.isabs(path) else os.path.join(root, path)
    img = bpy.data.images.load(path)
    w, h = img.size
    px = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, img.channels)[::-1, :, :3] * 255.0  # top row first
    views = {}
    for name, v in spec["views"].items():
        x0, y0, x1, y1 = v["crop"]
        crop = px[y0:y1, x0:x1]
        # Concept sheets use vignetted backdrops (this one runs from ~45 grey at the top to ~78 at the bottom,
        # as dark as the cloth), so the background is estimated per ROW from the crop's outer columns.
        edge = max(4, crop.shape[1] // 40)
        bg_row = np.median(np.concatenate([crop[:, :edge], crop[:, -edge:]], axis=1), axis=1)  # (rows, 3)
        fg = np.abs(crop - bg_row[:, None, :]).max(axis=2) > v.get("bg_tol", 22)
        frac_r, frac_c = fg.mean(axis=1), fg.mean(axis=0)
        if "bbox" in v:  # manual override, crop-relative px
            bx0, by0, bx1, by1 = v["bbox"]
        else:
            rr = np.where(frac_r > v.get("min_frac", 0.04))[0]
            cc = np.where(frac_c > v.get("min_frac", 0.04))[0]
            bx0, bx1, by0, by1 = cc[0], cc[-1], rr[0], rr[-1]
        views[name] = {"img": crop, "bbox": (float(bx0), float(by0), float(bx1), float(by1))}
        print(f"[parts] view {name}: crop {v['crop']}, figure bbox in crop "
              f"({bx0:.0f}, {by0:.0f}) - ({bx1:.0f}, {by1:.0f}) = {bx1 - bx0:.0f} x {by1 - by0:.0f} px")
    return views


def sample(views, p, n, lo, hi):
    best = max(rc.VIEWS.items(), key=lambda kv: n.dot(kv[1]) if kv[0] in views else -9)
    name = best[0]
    view = views[name]
    bx0, by0, bx1, by1 = view["bbox"]
    # horizontal image axis per view (the sheet shows the character facing the viewer on FRONT)
    if name == "front":
        u = (p.x - lo.x) / (hi.x - lo.x)
    elif name == "back":
        u = (hi.x - p.x) / (hi.x - lo.x)
    elif name == "right":  # camera at -X: forward (-Y) is image right
        u = (hi.y - p.y) / (hi.y - lo.y)
    else:  # left, camera at +X: back (+Y) is image right
        u = (p.y - lo.y) / (hi.y - lo.y)
    vv = (hi.z - p.z) / (hi.z - lo.z)
    col = bx0 + u * (bx1 - bx0)
    row = by0 + vv * (by1 - by0)
    img = view["img"]
    r0, c0 = int(np.clip(row - 2, 0, img.shape[0] - 5)), int(np.clip(col - 2, 0, img.shape[1] - 5))
    return img[r0:r0 + 5, c0:c0 + 5].reshape(-1, 3).mean(axis=0), name


def raised_per_face(iterations=10):
    """How far each face stands proud of a locally smoothed copy of the surface, in studs (chains, straps,
    belts, buckles read ~0.03-0.15; flat cloth ~0). Positive = sticks out."""
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    orig = np.array([v.co[:] for v in bm.verts])
    nrm = np.array([v.normal[:] for v in bm.verts])
    for _ in range(iterations):
        bmesh.ops.smooth_vert(bm, verts=bm.verts, factor=0.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
    disp = ((orig - np.array([v.co[:] for v in bm.verts])) * nrm).sum(axis=1)
    bm.free()
    scale = mw.to_scale().x
    return [float(disp[list(f.vertices)].mean()) * scale for f in me.polygons]


def near_path(p, part):
    """True when p is within part["radius"] studs of any polyline in part["path"] (lists of [x, y, z] points;
    a 2-number point [x, z] means any depth). "mirror_x": true also tests the paths mirrored across x = 0."""
    r = part.get("radius", 0.25)
    lines = []
    for line in part["path"]:  # a list of points, or {"pts": [...], "mirror": bool, "y": [lo, hi], "radius": r}
        opts = line if isinstance(line, dict) else {"pts": line}
        if "y" in opts and not opts["y"][0] <= p.y <= opts["y"][1]:
            continue
        pts = opts["pts"]
        lines.append((pts, opts.get("radius", r)))
        if opts.get("mirror", part.get("mirror_x", False)):
            lines.append(([[-q[0]] + list(q[1:]) for q in pts], opts.get("radius", r)))
    for line, r in lines:
        for q0, q1 in zip(line, line[1:]):
            if len(q0) == 2:  # [x, z]: ignore depth
                a, b, pt = Vector((q0[0], 0, q0[1])), Vector((q1[0], 0, q1[1])), Vector((p.x, 0, p.z))
            else:
                a, b, pt = Vector(q0), Vector(q1), p
            ab = b - a
            t = 0.0 if ab.length_squared == 0 else max(0.0, min(1.0, (pt - a).dot(ab) / ab.length_squared))
            if (a + ab * t - pt).length <= r:
                return True
    return False


def classify(views):
    centres, normals = face_centres()
    lo, hi = rc.bounds([ob])
    base = [np.array(c, dtype=np.float32) for c in spec.get("base_colors", [])]
    labels, used = [], {}
    face_raised = raised_per_face() if any("raised" in q for q in parts) else None
    for fi, (p, n) in enumerate(zip(centres, normals)):
        c, vname = sample(views, p, n, lo, hi)
        used[vname] = used.get(vname, 0) + 1
        pick = len(parts) - 1
        for i, part in enumerate(parts):
            if not in_region(p, part.get("region")):
                continue
            if "path" in part and not near_path(p, part):
                continue
            if "raised" in part and face_raised[fi] < part["raised"]:
                continue
            if "facing" in part:  # [dx, dy, dz, min_dot]: only faces whose normal points that way
                fx, fy, fz, mind = part["facing"]
                if n.dot(Vector((fx, fy, fz)).normalized()) < mind:
                    continue
            if "color" in part:
                d = float(np.linalg.norm(c - np.array(part["color"], dtype=np.float32)))
                if d > part.get("tol", 70) or any(d >= float(np.linalg.norm(c - b)) for b in base):
                    continue
            pick = i
            break
        labels.append(pick)
    print("[parts] faces sampled per view:", used)
    return labels


def copy_labels(src_blend):
    """Nearest-face-centre label transfer from an already split mesh (e.g. onto the Colab-painted copy)."""
    with bpy.data.libraries.load(src_blend) as (src, dst):
        dst.objects = list(src.objects)
    srcs = [o for o in dst.objects if o and o.type == "MESH"]
    pts, labs = [], []
    for s in srcs:
        for f in s.data.polygons:
            mat = s.data.materials[f.material_index] if s.data.materials else None
            if mat and mat.name in names:
                pts.append(s.matrix_world @ f.center)
                labs.append(names.index(mat.name))
    tree = KDTree(len(pts))
    for i, q in enumerate(pts):
        tree.insert(q, i)
    tree.balance()
    centres, _ = face_centres()
    return [labs[tree.find(p)[1]] for p in centres]


def smooth(labels, passes):
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    nbrs = [[g.index for e in f.edges for g in e.link_faces if g.index != f.index] for f in bm.faces]
    bm.free()
    fixed = {i for i, p in enumerate(parts) if "color" not in p and p.get("region") and i < len(parts) - 1}
    for _ in range(passes):
        new = list(labels)
        for i, ns in enumerate(nbrs):
            if not ns or labels[i] in fixed:
                continue
            counts = {}
            for j in ns:
                counts[labels[j]] = counts.get(labels[j], 0) + 1
            top, k = max(counts.items(), key=lambda kv: kv[1])
            if top != labels[i] and k >= max(2, (len(ns) * 2 + 2) // 3) and counts.get(labels[i], 0) <= 1:
                new[i] = top
        labels = new
    return labels


def apply(labels):
    keep_textures = a.get("labels-from") is not None  # painted mesh: keep its image material per part
    old = list(me.materials)
    me.materials.clear()
    mats = []
    for part in parts:
        mat = bpy.data.materials.get(part["name"]) or bpy.data.materials.new(part["name"])
        if keep_textures and old and old[0]:
            mat = old[0].copy()
            mat.name = part["name"]
        disp = [c / 255 for c in part.get("display", [128, 128, 128])]
        mat.diffuse_color = (*disp, 1)
        me.materials.append(mat)
        mats.append(mat)
    for f, lab in zip(me.polygons, labels):
        f.material_index = lab
    report = {}
    for i, part in enumerate(parts):
        faces = [f for f in me.polygons if f.material_index == i]
        report[part["name"]] = (len(faces), sum(len(f.vertices) - 2 for f in faces))
    for k, (nf, nt) in report.items():
        print(f"[parts]   {k:24s} {nf:6d} faces {nt:6d} tris" + ("   <-- over 20k" if nt > 20000 else ""))


def preview(out_dir, prefix):
    os.makedirs(out_dir, exist_ok=True)
    sc = rc.clay_scene(res=(800, 1000), workbench=True)
    sc.display.shading.color_type = "MATERIAL"
    lo, hi = rc.bounds([ob])
    mid = (lo + hi) / 2
    cam = rc.camera(ortho_scale=max(hi - lo) * 1.15)
    for view, d in rc.VIEWS.items():
        cam.location = mid + d * 40
        rc.look_at(cam, mid)
        rc.render(os.path.join(out_dir, f"{prefix}_parts_{view}.png"))
    bpy.data.objects.remove(cam)


if a.get("labels-from"):
    labels = copy_labels(os.path.abspath(a["labels-from"]))
else:
    labels = smooth(classify(load_views()), int(spec.get("smooth_passes", 2)))
apply(labels)
for o in [o for o in bpy.context.scene.objects if o.type not in ("MESH", "ARMATURE") or o.name.startswith("_")]:
    bpy.data.objects.remove(o)
if a.get("preview"):
    preview(os.path.abspath(a["preview"]), a.get("name", os.path.splitext(os.path.basename(a["out-blend"]))[0]))
for o in [o for o in bpy.context.scene.objects if o.name.startswith("_")]:
    bpy.data.objects.remove(o)
bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(a["out-blend"]))
print("[parts] saved", os.path.abspath(a["out-blend"]))
