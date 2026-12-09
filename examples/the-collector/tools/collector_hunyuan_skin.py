"""Fits the R15 Collector skeleton to the cleaned Hunyuan mesh (tools/collector_hunyuan_cleanup.py), audits the
fit, skins and exports.

  D:\\Blender\\blender.exe -b --factory-startup --python tools/collector_hunyuan_skin.py [-- --painted <painted.glb>]

Fit: joint HEIGHTS stay the rig's (the baked Enter / Exit / Claim clips and their foot-plant maths use the leg
lengths); joint X / Y move onto the mesh's measured centre lines (slice centroids, 2026-12-10):
  legs x +-0.66 -> +-1.0   spine y 0 -> -0.3   neck / head forward onto the hood   wrists in and up   hand tips
  inside the fingers.
Audit: every bone is sampled at 7 points and ray-parity tested against the mesh; the result is printed per bone
(inside fraction) and front / side X-ray overlays are rendered BEFORE skinning:
  assets/blender/preview/collector_hunyuan_fit_{front,side}.png
Accepted audit exceptions: RightUpperLeg x and LeftLowerLeg y read ~30-35% off centre because the tabard and
boot wraps are lopsided in the generated mesh (the mirrored bone reads 6% / 23%); hips and knees stay mirrored.
Skin: bone-heat weights; any vertex the solver leaves empty falls back to its nearest bone segment. The back crate
and canisters are 100% UpperTorso (rigid). Smoothed, max 4 influences (Roblox), normalised.

Out: assets/blender/collector_hunyuan_r15.blend, assets/fbx/collector_hunyuan_r15.fbx
"""

import bpy
import os
import sys
from mathutils import Vector
from mathutils.geometry import intersect_point_line

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLEAN = os.path.join(ROOT, "assets", "blender", "collector_hunyuan_clean.blend")
# --painted <glb>: skin the Colab-painted copy of the cleaned mesh instead (same shape and scale, with UVs + texture)
_argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
PAINTED = _argv[_argv.index("--painted") + 1] if "--painted" in _argv else None
RIG_BLEND = os.path.join(ROOT, "assets", "blender", "entity_collector_r15.blend")
OUT_BLEND = os.path.join(ROOT, "assets", "blender", "collector_hunyuan_r15.blend")
OUT_FBX = os.path.join(ROOT, "assets", "fbx", "collector_hunyuan_r15.fbx")
PREVIEW = os.path.join(ROOT, "assets", "blender", "preview")
NAME = "CollectorHunyuan"
SHIFT_Y = 0.4  # mesh back onto the rig's leg line (side fit check)
CRATE_Y, CRATE_Z = 1.05, 5.4  # behind the back and above the waist: crate + canisters

# Joint targets in studs, world space (x = entity left, -y = forward, z = up). Heights = the rig's.
FIT = {
    "LowerTorso": ((0, -0.30, 3.77), (0, -0.30, 4.63)),
    "UpperTorso": ((0, -0.30, 5.00), (0, -0.40, 8.48)),
    "Head": ((0, -0.45, 8.00), (0, -0.95, 9.60)),  # leans forward into the hood's centre
    "RightUpperArm": ((-2.20, -0.15, 7.46), (-2.60, -0.16, 5.95)),  # socket mid-sleeve, not on its inner edge
    "RightLowerArm": ((-2.60, -0.16, 5.95), (-2.64, -0.42, 4.65)),
    "RightHand": ((-2.64, -0.42, 4.65), (-2.46, -0.66, 3.05)),  # wrist -> palm (-2.61, -0.63) -> fingertips
    "RightUpperLeg": ((-0.98, 0.02, 3.98), (-1.02, 0.03, 1.99)),
    "RightLowerLeg": ((-1.02, 0.03, 1.99), (-1.08, -0.02, 0.85)),
    "RightFoot": ((-1.08, -0.02, 0.85), (-1.12, -1.30, 0.18)),  # to the toe cap
}
for k in [k for k in FIT if k.startswith("Right")]:
    (h, t) = FIT[k]
    FIT[k.replace("Right", "Left")] = ((-h[0], h[1], h[2]), (-t[0], t[1], t[2]))


def inside(ob, p_world, inv):
    """Ray parity along two axes: a point is inside if both rays cross the surface an odd number of times."""
    p = inv @ p_world
    votes = 0
    for d in (Vector((1, 0, 0)), Vector((0, -1, 0))):
        hits, o = 0, p.copy()
        for _ in range(64):
            ok, loc, _n, _i = ob.ray_cast(o, d)
            if not ok:
                break
            hits += 1
            o = loc + d * 1e-4
        votes += hits % 2
    return votes == 2


def audit(ob, rig, label):
    inv = ob.matrix_world.inverted()
    worst = []
    print(f"[audit:{label}] bone inside-mesh fraction (7 samples along each bone)")
    for b in rig.data.bones:
        if b.name == "HumanoidRootNode":
            continue
        h, t = rig.matrix_world @ b.head_local, rig.matrix_world @ b.tail_local
        pts = [h.lerp(t, i / 6) for i in range(7)]
        n = sum(inside(ob, p, inv) for p in pts)
        print(f"[audit:{label}]   {b.name:15s} {n}/7  head {tuple(round(c, 2) for c in h)} tail {tuple(round(c, 2) for c in t)}")
        if n < 6:
            worst.append(b.name)
    print(f"[audit:{label}] bones with points outside the mesh: {worst or 'none'}")
    return worst


# Centring: for each bone sample, the centre (bbox mid) of that body region's vertices at the sample's height.
REGION = {
    "LowerTorso": lambda p, s: abs(p.x) < 1.3 and p.y < CRATE_Y,
    "UpperTorso": lambda p, s: abs(p.x) < 1.3 and p.y < CRATE_Y,
    "Head": lambda p, s: abs(p.x) < 1.6 and p.y < CRATE_Y,
    "UpperArm": lambda p, s: p.x * s > 1.75 and p.y < CRATE_Y,  # not the harness strap to the crate
    "LowerArm": lambda p, s: p.x * s > 1.75 and p.y < CRATE_Y,
    "Hand": lambda p, s: p.x * s > 1.98 and p.y < CRATE_Y,  # the tabard reaches |x| 1.75-1.95 beside the hands
    "UpperLeg": lambda p, s: 0.15 < p.x * s < 1.95,
    "LowerLeg": lambda p, s: 0.15 < p.x * s < 1.95,
    "Foot": lambda p, s: 0.15 < p.x * s < 1.95,
}


def centring(ob, rig, label, tol=0.3):
    """Offset of each bone from its region's centre line, as a fraction of the region's half-thickness there
    (0 = dead centre, 1 = on the surface). Flags anything over tol. Absolute studs are printed too."""
    verts = [ob.matrix_world @ v.co for v in ob.data.vertices]
    bad = []
    print(f"[centre:{label}] max offset of the bone from the mesh centre line (studs, x / y), samples 1..5 of 7")
    for b in rig.data.bones:
        if b.name == "HumanoidRootNode":
            continue
        side = -1 if b.name.startswith("Right") else 1
        key = b.name.replace("Right", "").replace("Left", "")
        region = REGION[key]
        h, t = rig.matrix_world @ b.head_local, rig.matrix_world @ b.tail_local
        dx = dy = rx = ry = 0.0
        for i in range(1, 6):
            p = h.lerp(t, i / 6)
            sl = [v for v in verts if abs(v.z - p.z) < 0.12 and region(v, side)]
            if len(sl) < 6:
                continue
            x0, x1 = min(v.x for v in sl), max(v.x for v in sl)
            y0, y1 = min(v.y for v in sl), max(v.y for v in sl)
            if key in ("LowerTorso", "UpperTorso", "Head") and y1 < 0.3:
                y1 = CRATE_Y  # back fused into the crate here: its front face is the back surface
            cx, cy, hx, hy = (x0 + x1) / 2, (y0 + y1) / 2, max((x1 - x0) / 2, 0.2), max((y1 - y0) / 2, 0.2)
            if key == "Foot":
                cy = p.y  # the foot runs along y: only its x is checked
            ox, oy = abs(p.x - cx), abs(p.y - cy)
            dx, dy, rx, ry = max(dx, ox), max(dy, oy), max(rx, ox / hx), max(ry, oy / hy)
        # flag only real misses: over tol of the limb's half-thickness AND over 0.15 studs (thin hands read high %)
        flag = "" if max(rx, ry) <= tol or max(dx, dy) <= 0.15 else "   <-- off centre"
        if flag:
            bad.append(b.name)
        print(f"[centre:{label}]   {b.name:15s} x {dx:4.2f} ({rx:4.0%})  y {dy:4.2f} ({ry:4.0%}){flag}")
    print(f"[centre:{label}] off-centre bones (> {tol:.0%} of the limb's half-thickness): {bad or 'none'}")
    return bad


def overlay(ob, rig):
    marks = []
    for b in rig.data.bones:
        h, t = rig.matrix_world @ b.head_local, rig.matrix_world @ b.tail_local
        bpy.ops.mesh.primitive_cylinder_add(radius=0.08, depth=(t - h).length, location=(h + t) / 2)
        st = bpy.context.object
        st.rotation_euler = (t - h).to_track_quat("Z", "Y").to_euler()
        st.color = (1, 0.05, 0.05, 1)
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.14, location=h)
        bpy.context.object.color = (1, 0.8, 0.1, 1)
        marks += [st, bpy.context.object]
    ob.color = (0.75, 0.75, 0.78, 1)
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.display.shading.light = "STUDIO"
    sc.display.shading.color_type = "OBJECT"
    sc.display.shading.show_xray = True
    sc.display.shading.xray_alpha = 0.45
    sc.render.resolution_x, sc.render.resolution_y = 900, 1100
    cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = 11.6
    for label, loc in (("front", (0, -30, 5.1)), ("side", (30, 0, 5.1))):
        cam.location = loc
        cam.rotation_euler = (Vector((0, 0, 5.1)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = os.path.join(PREVIEW, f"collector_hunyuan_fit_{label}.png")
        bpy.ops.render.render(write_still=True)
    for m in marks + [cam]:
        bpy.data.objects.remove(m)


def fit_bones(rig):
    inv = rig.matrix_world.inverted()
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    eb = rig.data.edit_bones
    for e in eb:
        e.use_connect = False
    for name, (h, t) in FIT.items():
        e = eb[name]
        roll = e.roll
        e.head = inv @ Vector(h)
        e.tail = inv @ Vector(t)
        e.roll = roll
    bpy.ops.object.mode_set(mode="OBJECT")


def nearest_bone_fill(ob, rig, verts, skip=()):
    segs = [(b.name, rig.matrix_world @ b.head_local, rig.matrix_world @ b.tail_local)
            for b in rig.data.bones if b.name != "HumanoidRootNode" and b.name not in skip]
    groups = {g.name: g for g in ob.vertex_groups}
    for v in verts:
        p = ob.matrix_world @ v.co
        best, bd = None, 1e9
        for name, h, t in segs:
            q, f = intersect_point_line(p, h, t)
            q = h if f < 0 else t if f > 1 else q
            d = (p - q).length
            if d < bd:
                best, bd = name, d
        groups[best].add([v.index], 1.0, "REPLACE")


def main():
    if PAINTED:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=PAINTED)
        parts = [o for o in bpy.context.selected_objects if o.type == "MESH"]
        bpy.ops.object.select_all(action="DESELECT")
        for o in parts:
            o.select_set(True)
        bpy.context.view_layer.objects.active = parts[0]
        if len(parts) > 1:
            bpy.ops.object.join()
        ob = bpy.context.view_layer.objects.active
        ob.parent = None
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        for o in [o for o in bpy.data.objects if o.type == "EMPTY"]:
            bpy.data.objects.remove(o)
        ob.name = ob.data.name = NAME
    else:
        bpy.ops.wm.open_mainfile(filepath=CLEAN)
        ob = bpy.data.objects[NAME]
    ob.location.y += SHIFT_Y
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    bpy.ops.object.transform_apply(location=True)

    with bpy.data.libraries.load(RIG_BLEND) as (src, dst):
        dst.objects = [n for n in src.objects if n == "CollectorRig"]
    rig = dst.objects[0]
    bpy.context.scene.collection.objects.link(rig)

    audit(ob, rig, "before")
    centring(ob, rig, "before")
    fit_bones(rig)
    worst = audit(ob, rig, "after")
    worst += centring(ob, rig, "after")
    overlay(ob, rig)

    # skin: bone heat, then nearest-segment fill for anything the solver missed
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.parent_set(type="ARMATURE_AUTO")
    for b in rig.data.bones:
        if b.name not in ob.vertex_groups:
            ob.vertex_groups.new(name=b.name)
    empty = [v for v in ob.data.vertices if not any(g.weight > 1e-4 for g in v.groups)]
    print(f"[skin] bone heat left {len(empty)} of {len(ob.data.vertices)} verts unweighted -> nearest bone")
    nearest_bone_fill(ob, rig, empty)

    upper = ob.vertex_groups["UpperTorso"]
    rigid = [v.index for v in ob.data.vertices if v.co.y > CRATE_Y and v.co.z > CRATE_Z]
    root = ob.vertex_groups.get("HumanoidRootNode")

    def lock_crate():
        for g in ob.vertex_groups:
            g.remove(rigid)
        upper.add(rigid, 1.0, "REPLACE")

    # The hands hang against the tabard at rest, so bone heat hands tabard verts to the arms and they tear off
    # with a raised arm. Below the wrist a vert may keep arm / hand weight only if it IS the hand: outside the
    # tabard (|x| > 1.98), above the fingertips and within 0.75 of the hand bone. A straight |x| cut splits the
    # tabard (it reaches |x| 2.12) into spikes, so this follows the hand instead. Freed verts go to the nearest
    # non-arm bone, then the smoothing below blends the boundary.
    arm_groups = [g for g in ob.vertex_groups if g.name.endswith(("UpperArm", "LowerArm", "Hand"))]
    hands = {s: (rig.matrix_world @ rig.data.bones[f"{s}Hand"].head_local,
                 rig.matrix_world @ rig.data.bones[f"{s}Hand"].tail_local) for s in ("Right", "Left")}

    def is_hand(co):
        if abs(co.x) <= 1.98 or co.z <= 2.95:
            return False
        h, t = hands["Right" if co.x < 0 else "Left"]
        q, f = intersect_point_line(co, h, t)
        q = h if f < 0 else t if f > 1 else q
        return (co - q).length < 0.75

    freed = [v.index for v in ob.data.vertices if v.co.z < 4.6 and not is_hand(v.co)]
    for g in arm_groups:
        g.remove(freed)
    empty = [v for v in ob.data.vertices if not any(g.weight > 1e-4 for g in v.groups)]
    keep_rig_arms = {g.name for g in arm_groups}
    nearest_bone_fill(ob, rig, empty, skip=keep_rig_arms)
    print(f"[skin] tabard kept off the arms: {len(freed)} verts below the wrists, {len(empty)} refilled")
    lock_crate()
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode="WEIGHT_PAINT")
    bpy.ops.object.vertex_group_smooth(group_select_mode="ALL", factor=0.5, repeat=2)
    bpy.ops.object.vertex_group_limit_total(group_select_mode="ALL", limit=4)
    bpy.ops.object.vertex_group_normalize_all(group_select_mode="ALL", lock_active=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    lock_crate()
    if root:
        root.remove([v.index for v in ob.data.vertices])  # the root carries no skin

    # last guard: nothing may be left unweighted (it would stay at rest and stretch into spikes)
    stray = [v for v in ob.data.vertices if not any(g.weight > 1e-4 for g in v.groups)]
    nearest_bone_fill(ob, rig, stray)
    unweighted = sum(1 for v in ob.data.vertices if not any(g.weight > 1e-4 for g in v.groups))
    over4 = sum(1 for v in ob.data.vertices if sum(1 for g in v.groups if g.weight > 1e-4) > 4)
    per_bone = {g.name: sum(1 for v in ob.data.vertices for e in v.groups if e.group == g.index and e.weight > 0.05)
                for g in ob.vertex_groups}
    print(f"[skin] verts {len(ob.data.vertices)}, unweighted {unweighted}, >4 influences {over4}, rigid crate {len(rigid)}")
    print("[skin] verts per bone (w > 0.05):", per_bone)

    textured = any(m and m.use_nodes and any(nd.type == "TEX_IMAGE" for nd in m.node_tree.nodes)
                   for m in ob.data.materials)
    if textured:  # painted on Colab (Hunyuan3D-Paint): keep its UVs and texture
        print("[skin] keeping the painted material(s):", [m.name for m in ob.data.materials if m])
    else:
        mat = bpy.data.materials.new("CollectorCharcoal")
        mat.diffuse_color = (0.08, 0.08, 0.09, 1)
        mat.use_nodes = True
        bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf:  # mid-grey clay until textures exist: folds and tears read in the pose checks
            bsdf.inputs["Base Color"].default_value = (0.22, 0.22, 0.24, 1)
            bsdf.inputs["Roughness"].default_value = 0.85
        ob.data.materials.clear()
        ob.data.materials.append(mat)
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.export_scene.fbx(filepath=OUT_FBX, use_selection=True, apply_scale_options="FBX_SCALE_UNITS",
                             axis_forward="Z", axis_up="Y", add_leaf_bones=False, bake_anim=False,
                             path_mode="COPY", embed_textures=True, use_mesh_modifiers=False,
                             use_armature_deform_only=True)
    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
    print("[skin] wrote", OUT_FBX, "and", OUT_BLEND, "| audit outside:", worst or "none")


main()
