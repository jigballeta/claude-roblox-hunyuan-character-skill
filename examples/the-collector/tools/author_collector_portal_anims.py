"""THE COLLECTOR: R15 entrance / exit clips through the crimson portal, authored and previewed in Blender.

  blender -b --factory-startup --python tools/author_collector_portal_anims.py -- --mode enter
  blender -b --factory-startup --python tools/author_collector_portal_anims.py -- --mode exit
  (add --stills 30 50 ... to render PNG frames instead of the MP4, --no-render to only bake)

Needs assets/blender/entity_collector_r15.blend (tools/collector_r15_rig.py) and
assets/blender/CollectorPortal.blend (tools/build_collector_portal.py).

Poses are written in the game's channel format (degrees about the entity's right / up / forward axes,
stacked down the hierarchy; HumanoidRootNode also gets a studs offset, see EntityMotion.channelsGoal).
Each clip becomes a Blender action with Bezier keys; arms, hands and head trail the body (follow-through),
the standing foot stays flat and the hip height is solved from the legs so the planted foot never floats.
The action is then sampled at 30 fps and decomposed back into channels:
  assets/animations/collector_portal_clips.json  -> merged into CollectorAnims by author_entity_anims.py
Root motion: the server tweens the entity root linearly (ServerTween); the clip's root forward offset
carries the difference, so the heavy steps surge and stop while the server stays simple.
"""
import json
import math
import os
import sys

import bpy
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.abspath(os.path.join(HERE, ".."))
sys.path.append(HERE)
import animate_collector_portal as acp  # noqa: E402

RIG_BLEND = os.path.join(ROOT_DIR, "assets", "blender", "entity_collector_r15.blend")
OUT_JSON = os.path.join(ROOT_DIR, "assets", "animations", "collector_portal_clips.json")
PREVIEW = os.path.join(ROOT_DIR, "assets", "blender", "preview")
PORTAL_SCALE = 1.3  # the Collector is ~10 studs tall: the in-game portal grows to match
BAKE_FPS = 30
BLEND_FRAMES = 7  # ~0.3 s cross-fade between the idle and a clip (EntityMotion uses the same for these states)

ROOTB = "HumanoidRootNode"
BONES = [ROOTB, "LowerTorso", "UpperTorso", "Head",
         "RightUpperArm", "RightLowerArm", "RightHand", "LeftUpperArm", "LeftLowerArm", "LeftHand",
         "RightUpperLeg", "RightLowerLeg", "RightFoot", "LeftUpperLeg", "LeftLowerLeg", "LeftFoot"]
SIDE = {"Right": 1, "Left": -1}  # +1: on the entity's right
# follow-through: these bones reach each beat later than the body
LAG = {"UpperTorso": 0.03, "Head": 0.07, "RightUpperArm": 0.05, "LeftUpperArm": 0.05,
       "RightLowerArm": 0.09, "LeftLowerArm": 0.09, "RightHand": 0.13, "LeftHand": 0.13}
THIGH, SHIN, ANKLE, HIP = 1.99, 1.14, 0.85, 3.98  # studs


# ---------------------------------------------------------------- pose helpers (channel format)
def limb(s, raise_=0.0, out=0.0, inward=0.0):
    return [raise_, SIDE[s] * inward, -SIDE[s] * out]


def knee(bend):
    return [-bend, 0.0, 0.0]


def rot(pitch=0.0, yaw=0.0, roll=0.0):
    return [pitch, yaw, roll]


def rest():
    p = {b: [0.0, 0.0, 0.0] for b in BONES}
    p.update({
        "UpperTorso": rot(-18), "Head": rot(-18),
        "RightUpperArm": limb("Right", 4, 12), "LeftUpperArm": limb("Left", 4, 12),
        "RightLowerArm": rot(10), "LeftLowerArm": rot(10),
        "RightUpperLeg": limb("Right", 4, 3), "LeftUpperLeg": limb("Left", 4, 3),
        "RightLowerLeg": knee(8), "LeftLowerLeg": knee(8),
    })
    return p


def idle(t):
    a = math.tau * t / 2.4
    p = rest()
    p["UpperTorso"] = rot(-18 + 5 * math.sin(a))
    p["Head"] = rot(-18 + 2.5 * math.sin(a - 0.5), 24 * math.sin(a), 3 * math.sin(a))
    for s, lag in (("Right", 0.0), ("Left", 0.35)):
        p[f"{s}UpperArm"] = limb(s, 4 + 4 * math.sin(a - 0.7 - lag), 12 + 2 * math.sin(a - 0.7 - lag))
        p[f"{s}LowerArm"] = rot(10 + 2.5 * math.sin(a - 1.1 - lag))
        p[f"{s}Hand"] = [5 * math.sin(a - 1.5 - lag), SIDE[s] * 6 * math.sin(2 * a - lag), 0]
    return finish(p, dip=-0.02 + 0.06 * math.sin(a))


def finish(p, foot=None, dip=0.0, x=0.0, z=0.0):
    """Flat feet (plus per-foot extra pitch: + toes up / heel strike, - toes down / toe-off),
    hip height solved so the lower foot touches the floor, plus a stomp dip and root offsets."""
    p = {b: list(v) for b, v in p.items()}
    foot = foot or {}
    drops = []
    for s in ("Right", "Left"):
        a1 = p["LowerTorso"][0] + p[f"{s}UpperLeg"][0]
        a2 = a1 + p[f"{s}LowerLeg"][0]
        p[f"{s}Foot"] = [-a2 + foot.get(s, 0.0), 0.0, 0.0]
        drops.append(THIGH * math.cos(math.radians(a1)) + SHIN * math.cos(math.radians(a2)) + ANKLE)
    p[ROOTB] = [0.0, 0.0, 0.0, x, max(drops) - HIP + dip, z]
    return p


def ease(k):
    k = min(1.0, max(0.0, k))
    return k * k * (3 - 2 * k)


def distance_curve(segments):
    """segments: [(t0, t1, studs)] eased surges -> D(t)."""
    def d(t):
        return sum(dist * ease((t - t0) / (t1 - t0)) for t0, t1, dist in segments)
    return d


# ---------------------------------------------------------------- THE CLIPS
def enter_clip():
    """2.6 s: crouched inside the void, a hand thrusts out and grips the rim, it drags itself through in
    two heavy stomping steps (stooped under the rim), rises to full height, spreads its arms, cocks its
    head at the room and settles into its hunched rest."""
    R, L = "Right", "Left"
    b = rest()

    def beat(**over):
        nonlocal b
        b = {**b, **over}
        return b

    crouch = beat(LowerTorso=rot(-8), UpperTorso=rot(-34), Head=rot(18),
                  RightUpperArm=limb(R, 20, 14), RightLowerArm=rot(20), RightHand=rot(10),
                  LeftUpperArm=limb(L, 10, 14), LeftLowerArm=rot(16),
                  RightUpperLeg=limb(R, 30, 4), RightLowerLeg=knee(50),
                  LeftUpperLeg=limb(L, 30, 4), LeftLowerLeg=knee(50))
    beats = [(0.00, finish(crouch))]
    beats.append((0.28, finish(beat(RightUpperArm=limb(R, 95, 24, 6), RightLowerArm=rot(-4),
                                    RightHand=rot(-35), UpperTorso=rot(-36), Head=rot(22, 0, 4)))))
    beats.append((0.48, finish(beat(RightUpperArm=limb(R, 80, 26), RightLowerArm=rot(18), RightHand=rot(40),
                                    LeftUpperArm=limb(L, 40, 22), LeftLowerArm=rot(25),
                                    UpperTorso=rot(-38), Head=rot(26, -8, 6)))))
    # step 1: left leg
    beats.append((0.66, finish(beat(LeftUpperLeg=limb(L, 50, 6), LeftLowerLeg=knee(70),
                                    RightUpperLeg=limb(R, 24, 4), RightLowerLeg=knee(40),
                                    RightUpperArm=limb(R, 70, 24), UpperTorso=rot(-34)), foot={L: -15})))
    beats.append((0.92, finish(beat(LeftUpperLeg=limb(L, 34, 6), LeftLowerLeg=knee(10),
                                    RightUpperLeg=limb(R, -8, 4), RightLowerLeg=knee(22),
                                    RightUpperArm=limb(R, 40, 20), RightLowerArm=rot(30), RightHand=rot(10),
                                    LeftUpperArm=limb(L, -10, 16), LeftLowerArm=rot(14),
                                    UpperTorso=rot(-30), Head=rot(20, 6, -3)), foot={L: 18, R: -20})))
    beats.append((1.04, finish(beat(LeftUpperLeg=limb(L, 28, 6), LeftLowerLeg=knee(26),
                                    UpperTorso=rot(-36), Head=rot(12),
                                    RightUpperArm=limb(R, 22, 22), LeftUpperArm=limb(L, 8, 18)),
                               foot={R: -12}, dip=-0.25)))
    # step 2: right leg
    beats.append((1.20, finish(beat(RightUpperLeg=limb(R, 30, 5), RightLowerLeg=knee(75),
                                    LeftUpperLeg=limb(L, 12, 6), LeftLowerLeg=knee(18),
                                    UpperTorso=rot(-28), Head=rot(16),
                                    LeftUpperArm=limb(L, 30, 20), LeftLowerArm=rot(24),
                                    RightUpperArm=limb(R, -12, 18), RightLowerArm=rot(12)), foot={R: -15})))
    beats.append((1.44, finish(beat(RightUpperLeg=limb(R, 32, 8), RightLowerLeg=knee(10),
                                    LeftUpperLeg=limb(L, -10, 6), LeftLowerLeg=knee(24)),
                               foot={R: 16, L: -18})))
    beats.append((1.56, finish(beat(RightUpperLeg=limb(R, 24, 8), RightLowerLeg=knee(28),
                                    UpperTorso=rot(-34), Head=rot(8),
                                    LeftUpperArm=limb(L, 14, 20), RightUpperArm=limb(R, 6, 20)),
                               foot={L: -10}, dip=-0.3)))
    # rise, spread, head cock, settle
    beats.append((1.85, finish(beat(RightUpperLeg=limb(R, 4, 12), RightLowerLeg=knee(16),
                                    LeftUpperLeg=limb(L, 4, 12), LeftLowerLeg=knee(16),
                                    LowerTorso=rot(-2), UpperTorso=rot(-8), Head=rot(-4),
                                    RightUpperArm=limb(R, 42, 20, 4), RightLowerArm=rot(52), RightHand=rot(30),
                                    LeftUpperArm=limb(L, 38, 22, 4), LeftLowerArm=rot(48), LeftHand=rot(30)))))
    beats.append((2.15, finish(beat(Head=rot(-8, 14, -16), UpperTorso=rot(-4, 6, 0),
                                    RightHand=rot(55), LeftHand=rot(55),
                                    RightUpperArm=limb(R, 48, 24, 6), LeftUpperArm=limb(L, 44, 26, 6),
                                    RightLowerArm=rot(60), LeftLowerArm=rot(56)))))
    beats.append((2.60, finish(rest())))
    d = distance_curve([(0.0, 0.28, 0.3), (0.66, 1.04, 2.4), (1.04, 1.2, 0.1), (1.2, 1.56, 2.5),
                        (1.56, 1.9, 0.3)])
    return {"Duration": 2.6, "Beats": beats, "D": d, "Tween": (0.28, 1.9, 5.6)}


def exit_clip():
    """1.8 s: stops and straightens, slowly turns over its right shoulder (~90 deg, torso first, head after) to stare back at the room,
    snaps forward into a stoop, grabs the rim with both hands, hauls itself through in two steps and
    lunges into the void with its arms trailing behind."""
    R, L = "Right", "Left"
    b = rest()

    def beat(**over):
        nonlocal b
        b = {**b, **over}
        return b

    beats = [(0.00, finish(b))]
    beats.append((0.22, finish(beat(UpperTorso=rot(-6), Head=rot(-6),
                                    RightUpperArm=limb(R, 4, 10), LeftUpperArm=limb(L, 4, 10)))))
    # slow look back over the right shoulder (~90 deg total): the torso starts the turn, the head follows
    beats.append((0.40, finish(beat(Head=rot(-2, -18, 2), UpperTorso=rot(-6, -18, 0), LowerTorso=rot(0, -6, 0)))))
    beats.append((0.58, finish(beat(Head=rot(2, -50, 6), UpperTorso=rot(-6, -28, 0), LowerTorso=rot(0, -10, 0),
                                    LeftUpperArm=limb(L, 10, 14), RightUpperArm=limb(R, -4, 12)))))
    beats.append((0.80, finish(beat(Head=rot(4, -56, 12)))))  # holds the stare, a slow tilt creeping in
    beats.append((0.98, finish(beat(Head=rot(16), UpperTorso=rot(-42), LowerTorso=rot(-6),
                                    RightUpperArm=limb(R, 70, 40), RightLowerArm=rot(10), RightHand=rot(-30),
                                    LeftUpperArm=limb(L, 70, 40), LeftLowerArm=rot(10), LeftHand=rot(-30)))))
    beats.append((1.00, finish(beat(RightUpperLeg=limb(R, 45, 6), RightLowerLeg=knee(65)), foot={R: -15})))
    beats.append((1.18, finish(beat(RightUpperLeg=limb(R, 30, 6), RightLowerLeg=knee(14),
                                    LeftUpperLeg=limb(L, -8, 4), LeftLowerLeg=knee(20),
                                    RightHand=rot(40), LeftHand=rot(40),
                                    RightUpperArm=limb(R, 50, 36), LeftUpperArm=limb(L, 50, 36),
                                    RightLowerArm=rot(30), LeftLowerArm=rot(30)), foot={R: 14, L: -16})))
    beats.append((1.28, finish(beat(RightUpperLeg=limb(R, 26, 6), RightLowerLeg=knee(24)),
                               foot={L: -10}, dip=-0.2)))
    beats.append((1.40, finish(beat(LeftUpperLeg=limb(L, 40, 6), LeftLowerLeg=knee(70),
                                    RightUpperLeg=limb(R, 4, 6), RightLowerLeg=knee(16),
                                    RightUpperArm=limb(R, 10, 30), LeftUpperArm=limb(L, 10, 30),
                                    RightLowerArm=rot(40), LeftLowerArm=rot(40)), foot={L: -15})))
    beats.append((1.62, finish(beat(UpperTorso=rot(-52), Head=rot(10),
                                    LeftUpperLeg=limb(L, 30, 6), LeftLowerLeg=knee(12),
                                    RightUpperLeg=limb(R, -12, 6), RightLowerLeg=knee(20),
                                    RightUpperArm=limb(R, -35, 20), LeftUpperArm=limb(L, -35, 20),
                                    RightLowerArm=rot(10), LeftLowerArm=rot(10),
                                    RightHand=rot(-20), LeftHand=rot(-20)), foot={L: 12, R: -20})))
    beats.append((1.80, finish(b, foot={R: -20})))
    d = distance_curve([(0.9, 1.28, 1.9), (1.28, 1.4, 0.1), (1.4, 1.8, 2.6)])
    return {"Duration": 1.8, "Beats": beats, "D": d, "Tween": (0.9, 1.8, 4.6)}


CLAIM_GRAB, CLAIM_STASH = 0.86, 1.95  # the claw closes on the Idol / the Idol drops into the back crate


def claim_clip():
    """2.3 s, standing over a dropped Idol: plants its feet, sinks into a squat-stoop with the left hand
    braced on its knee, the right claw sweeps down open and snaps shut on the Idol (body dips), rises
    drawing it up to the hood, tilts its head over it greedily, then swings it over the right shoulder
    into the crate on its back and settles."""
    R, L = "Right", "Left"
    b = rest()

    def beat(**over):
        nonlocal b
        b = {**b, **over}
        return b

    beats = [(0.00, finish(b))]
    beats.append((0.22, finish(beat(RightUpperLeg=limb(R, 4, 9), LeftUpperLeg=limb(L, 4, 9),
                                    UpperTorso=rot(-22), Head=rot(-10)))))
    # sink and reach (claw open)
    beats.append((0.62, finish(beat(LowerTorso=rot(-32), UpperTorso=rot(-42), Head=rot(46),
                                    RightUpperLeg=limb(R, 78, 9), RightLowerLeg=knee(98),
                                    LeftUpperLeg=limb(L, 74, 9), LeftLowerLeg=knee(94),
                                    RightUpperArm=limb(R, 84, 0, 16), RightLowerArm=rot(16), RightHand=rot(-34),
                                    LeftUpperArm=limb(L, 58, 18, 8), LeftLowerArm=rot(40), LeftHand=rot(20)))))
    # grab: claw snaps shut, the body dips into it
    beats.append((CLAIM_GRAB, finish(beat(RightUpperArm=limb(R, 80, -2, 18), RightLowerArm=rot(6),
                                          RightHand=rot(46), Head=rot(50)), dip=-0.35)))
    # rise, drawing it up to the hood
    beats.append((1.25, finish(beat(LowerTorso=rot(-4), UpperTorso=rot(-12), Head=rot(-6, 0, 0),
                                    RightUpperLeg=limb(R, 6, 9), RightLowerLeg=knee(14),
                                    LeftUpperLeg=limb(L, 6, 9), LeftLowerLeg=knee(14),
                                    RightUpperArm=limb(R, 34, 2, 26), RightLowerArm=rot(92), RightHand=rot(30),
                                    LeftUpperArm=limb(L, 10, 14), LeftLowerArm=rot(14), LeftHand=rot(0)))))
    # inspect: the hood tilts over the Idol, a slow greedy turn
    beats.append((1.52, finish(beat(Head=rot(-14, 18, -16), UpperTorso=rot(-14, 6, 0),
                                    RightUpperArm=limb(R, 38, 0, 30), RightLowerArm=rot(96), RightHand=rot(18)))))
    # wind back and toss it over the shoulder into the crate
    beats.append((1.78, finish(beat(Head=rot(-6, 4, 0), UpperTorso=rot(-6, -10, 0),
                                    RightUpperArm=limb(R, 150, 8, 4), RightLowerArm=rot(70), RightHand=rot(20)))))
    beats.append((CLAIM_STASH, finish(beat(RightUpperArm=limb(R, 168, 4, 2), RightLowerArm=rot(96),
                                           RightHand=rot(-24), UpperTorso=rot(-2, -6, 0)), dip=-0.05)))
    beats.append((2.30, finish(rest())))
    return {"Duration": 2.3, "Beats": beats, "D": distance_curve([]), "Tween": (0.0, 1.0, 0.0)}


def expand(clip):
    """Per-bone lagged keys, resampled on the union of all key times (so every Blender key sees the
    whole pose), plus the root forward residual against the server's linear tween."""
    dur = clip["Duration"]
    t0, t1, dist = clip["Tween"]
    per_bone = {}
    times = set()
    for bone in BONES:
        lag = LAG.get(bone, 0.0)
        keys = []
        for i, (t, pose) in enumerate(clip["Beats"]):
            tk = t if i == 0 else min(dur, t + lag)
            if keys and tk <= keys[-1][0]:
                keys[-1] = (tk, pose[bone])
            else:
                keys.append((tk, pose[bone]))
        per_bone[bone] = keys
        times.update(k[0] for k in keys)

    def at(bone, t):
        keys = per_bone[bone]
        if t <= keys[0][0]:
            return list(keys[0][1])
        for (ta, va), (tb, vb) in zip(keys, keys[1:]):
            if t <= tb:
                w = ease((t - ta) / (tb - ta)) if tb > ta else 1.0
                return [a + (bb - a) * w for a, bb in zip(va, vb)]
        return list(keys[-1][1])

    out = []
    for t in sorted(times):
        pose = {b: at(b, t) for b in BONES}
        tween = dist * min(1.0, max(0.0, (t - t0) / (t1 - t0)))
        pose[ROOTB][5] += clip["D"](t) - tween
        out.append((t, pose))
    return out


# ---------------------------------------------------------------- channels <-> Blender pose
RIGHT, UP, FWD = Vector((-1, 0, 0)), Vector((0, 0, 1)), Vector((0, -1, 0))  # armature space
BASIS = Matrix((RIGHT, UP, -FWD)).transposed()  # columns: right, up, back (right-handed)


def turn(ch):
    r = lambda axis, deg: Matrix.Rotation(math.radians(deg), 3, axis)  # noqa: E731
    return r(UP, ch[1]) @ r(RIGHT, ch[0]) @ r(FWD, ch[2])


def apply_pose(rig, pose, scale):
    """Channels -> pose bone quaternions / root location (mirrors EntityMotion.channelsGoal)."""
    world = {}
    out = {}
    for bone in BONES:
        db = rig.data.bones[bone]
        rr = db.matrix_local.to_3x3()
        wp = world[db.parent.name] if db.parent else Matrix.Identity(3)
        d = turn(pose[bone])
        world[bone] = d @ wp
        basis = rr.inverted() @ (wp.inverted() @ d @ wp) @ rr
        loc = Vector((0, 0, 0))
        if bone == ROOTB:
            ch = pose[bone]
            loc = rr.inverted() @ ((RIGHT * ch[3] + UP * ch[4] + FWD * ch[5]) / scale)
        out[bone] = (basis.to_quaternion(), loc)
    return out


def read_pose(rig, scale):
    """Evaluated pose -> channels (the bake)."""
    world = {}
    pose = {}
    for bone in BONES:
        pb = rig.pose.bones[bone]
        db = rig.data.bones[bone]
        w = pb.matrix.to_3x3().normalized() @ db.matrix_local.to_3x3().inverted()
        wp = world[db.parent.name] if db.parent else Matrix.Identity(3)
        world[bone] = w
        m = BASIS.transposed() @ (w @ wp.inverted()) @ BASIS
        e = m.to_euler("ZXY")
        ch = [math.degrees(e.x), math.degrees(e.y), -math.degrees(e.z)]
        if bone == ROOTB:
            v = (pb.matrix.translation - db.head_local) * scale
            ch += [v.dot(RIGHT), v.dot(UP), v.dot(FWD)]
        pose[bone] = [round(c, 3) for c in ch]
    return pose


def key_action(rig, name, keyed, scale, fps):
    """keyed: [(t, pose)] -> a new Bezier action on the rig (frame 1 = t 0)."""
    act = bpy.data.actions.new(name)
    rig.animation_data_create()
    rig.animation_data.action = act
    prev = {}
    for t, pose in keyed:
        f = 1 + t * fps
        for bone, (q, loc) in apply_pose(rig, pose, scale).items():
            pb = rig.pose.bones[bone]
            pb.rotation_mode = "QUATERNION"
            if bone in prev and prev[bone].dot(q) < 0:
                q = -q
            prev[bone] = q
            pb.rotation_quaternion = q
            pb.keyframe_insert("rotation_quaternion", frame=f)
            if bone == ROOTB:
                pb.location = loc
                pb.keyframe_insert("location", frame=f)
    return act


def bake(rig, act, duration, scale, fps):
    rig.animation_data.action = act
    s = bpy.context.scene
    keys = []
    n = int(round(duration * BAKE_FPS))
    for i in range(n + 1):
        t = duration * i / n
        f = 1 + t * fps
        s.frame_set(int(math.floor(f)), subframe=f - math.floor(f))
        keys.append({"T": round(t, 4), "Pose": read_pose(rig, scale)})
    return keys


# ---------------------------------------------------------------- preview scene
def load_rig():
    with bpy.data.libraries.load(RIG_BLEND) as (src, dst):
        dst.objects = list(src.objects)
    holder = bpy.data.objects.new("ServerRoot", None)
    bpy.context.scene.collection.objects.link(holder)
    rig = None
    for ob in dst.objects:
        bpy.context.scene.collection.objects.link(ob)
        if ob.type == "ARMATURE":
            rig = ob
    rig.parent = holder
    return rig, holder, [o for o in dst.objects if o.type == "MESH"]


def scale_portal():
    keep = {"Cam", "AREA", "AREA.001", "Plane", "Plane.001", "ServerRoot"}
    root = bpy.data.objects.new("PortalRoot", None)
    root.scale = (PORTAL_SCALE,) * 3
    bpy.context.scene.collection.objects.link(root)
    for ob in list(bpy.context.scene.objects):
        if ob is not root and ob.parent is None and ob.name not in keep and ob.type != "CAMERA":
            ob.parent = root


def key_camera(cam, frames, a, b, target):
    cam.animation_data_clear()
    for f, loc in ((1, a), (frames, b)):
        cam.location = loc
        cam.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_euler", frame=f)


def set_visible(meshes, f, on):
    for ob in meshes:
        ob.hide_render = not on
        ob.keyframe_insert("hide_render", frame=f)


def nla(rig, base, strips):
    ad = rig.animation_data
    ad.action = None
    t0 = ad.nla_tracks.new()
    st = t0.strips.new("Idle", 1, base)
    st.repeat = 40
    st.extrapolation = "HOLD"
    for name, start, act in strips:
        tr = ad.nla_tracks.new()
        s = tr.strips.new(name, int(start), act)
        s.extrapolation = "NOTHING"
        # ease into the clip and back out into the idle (its head already sweeps the room), no pops
        s.use_auto_blend = False
        s.blend_in = s.blend_out = BLEND_FRAMES


IDOL_FBX = os.path.join(ROOT_DIR, "assets", "fbx", "cursed_mascot_idol.fbx")


def hand_point(rig):
    """World point inside the closed right claw."""
    pb = rig.pose.bones["RightHand"]
    return rig.matrix_world @ pb.head.lerp(pb.tail, 0.55)


def stage_idol(rig, start, light, fps):
    """The dropped Idol on the floor under the claw; it rides the hand from the grab to the stash."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=IDOL_FBX)
    parts = [o for o in bpy.data.objects if o not in before]
    idol = bpy.data.objects.new("Idol", None)
    bpy.context.scene.collection.objects.link(idol)
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(c) for o in parts if o.type == "MESH" for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    k = 1.7 / max(1e-3, hi.z - lo.z)  # a 1.7-stud Idol
    centre = Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, (lo.z + hi.z) / 2))
    for o in parts:
        if o.parent is None:
            o.parent = idol
            o.matrix_parent_inverse = Matrix.Scale(k, 4) @ Matrix.Translation(-centre)
    s = bpy.context.scene
    f_grab = int(round(1 + (start + CLAIM_GRAB) * fps))
    f_stash = int(round(1 + (start + CLAIM_STASH) * fps))
    s.frame_set(f_grab)
    grab = hand_point(rig)
    floor = Vector((grab.x, grab.y, 0.85))
    print(f"[anim] claw at the grab: z {grab.z:.2f} (Idol centre {floor.z})")
    idol.location = floor
    idol.keyframe_insert("location", frame=1)
    idol.keyframe_insert("location", frame=f_grab - 1)
    idol.scale = (1, 1, 1)
    idol.keyframe_insert("scale", frame=f_stash)
    offset = floor - grab
    for f in range(f_grab, f_stash + 3):
        s.frame_set(f)
        blend = min(1.0, (f - f_grab) / 3)  # the claw has it: the small gap closes over three frames
        idol.location = hand_point(rig) + offset * (1 - blend)
        idol.keyframe_insert("location", frame=f)
    idol.scale = (0, 0, 0)
    idol.keyframe_insert("scale", frame=f_stash + 2)
    light.location = floor + Vector((0, -0.6, 0.8))
    for f, e in ((1, 90), (f_grab, 140), (f_stash, 60), (f_stash + 3, 0)):
        light.data.energy = e
        light.data.keyframe_insert("energy", frame=f)
    s.frame_set(1)


def main():
    global RIG_BLEND, OUT_JSON
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    mode = argv[argv.index("--mode") + 1] if "--mode" in argv else "enter"
    # --rig <blend> --tag <name>: bake / preview against another skin + skeleton (e.g. the Hunyuan Collector,
    # tools/collector_hunyuan_skin.py) without touching the live clips JSON or previews
    tag = ("_" + argv[argv.index("--tag") + 1]) if "--tag" in argv else ""
    if "--rig" in argv:
        RIG_BLEND = os.path.abspath(argv[argv.index("--rig") + 1])
        OUT_JSON = OUT_JSON.replace(".json", (tag or "_alt") + ".json")
    stills = [int(a) for a in argv[argv.index("--stills") + 1:] if a.isdigit()] if "--stills" in argv else []
    fps = acp.FPS
    clip_name = {"enter": "Enter", "exit": "Exit", "claim": "Claim"}[mode]
    portal_light = None
    if mode == "claim":
        start = 0.4
        acp.T_END = 3.4
        bpy.ops.wm.read_factory_settings(use_empty=True)
        portal_light = acp.scene_setup()  # same room, bloom and camera rig, no portal
    else:
        acp.T_CLOSE = 4.0 if mode == "enter" else 2.75
        start = 0.95 if mode == "enter" else 0.85
        acp.T_SHUT, acp.T_END = acp.T_CLOSE + 0.45, acp.T_CLOSE + 1.5
        acp.build_animation()
        scale_portal()
    rig, holder, meshes = load_rig()
    scale = rig.scale.x
    frames = bpy.context.scene.frame_end

    clips = {"Enter": enter_clip(), "Exit": exit_clip(), "Claim": claim_clip()}
    acts, baked = {}, {}
    for name, c in clips.items():
        keyed = expand(c)
        acts[name] = key_action(rig, f"Collector_{name}", keyed, scale, fps)
        baked[name] = {"Duration": c["Duration"], "Loop": False, "Snap": 0, "Smooth": False,
                       "ServerTween": {"Start": c["Tween"][0], "End": c["Tween"][1], "Studs": c["Tween"][2]},
                       "Keys": bake(rig, acts[name], c["Duration"], scale, fps)}
        # round-trip check: the baked channels at authored key times must match what was authored
        worst = 0.0
        for t, pose in keyed:
            f = 1 + t * fps
            bpy.context.scene.frame_set(int(math.floor(f)), subframe=f - math.floor(f))
            got = read_pose(rig, scale)
            for bone in BONES:
                worst = max(worst, max(abs(x - y) for x, y in zip(got[bone], pose[bone])))
        print(f"[anim] {name}: {len(keyed)} keys, baked {len(baked[name]['Keys'])}, round-trip error {worst:.3f}")
    # where the claw closes, relative to the root (right / forward studs): the server stops it there
    rig.animation_data.action = acts["Claim"]
    fg = 1 + CLAIM_GRAB * fps
    bpy.context.scene.frame_set(int(fg), subframe=fg - int(fg))
    grab = hand_point(rig)
    baked["Claim"]["Grab"] = {"T": CLAIM_GRAB, "Right": round(-grab.x, 3), "Forward": round(-grab.y, 3),
                              "Up": round(grab.z, 3)}
    baked["Claim"]["Stash"] = CLAIM_STASH
    print("[anim] Claim grab point (right, forward, up):", baked["Claim"]["Grab"])
    idle_keys = [(i * 0.1, idle(i * 0.1)) for i in range(25)]
    idle_act = key_action(rig, "Collector_Idle", idle_keys, scale, fps)
    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as fh:
        json.dump({"Bones": BONES, "Clips": baked}, fh)
    print("[anim] wrote", OUT_JSON)

    c = clips[clip_name]
    f_start = 1 + start * fps
    t0, t1, dist = c["Tween"]
    nla(rig, idle_act, [(mode, f_start, acts[clip_name])])
    if mode == "claim":
        y0, direction = 0.0, 0
        key_camera(bpy.context.scene.camera, frames, (-14.5, -25.0, 8.0), (-12.5, -21.5, 7.6), (0, -2.2, 4.8))
        stage_idol(rig, start, portal_light, fps)
    elif mode == "enter":
        y0 = 3.0
        holder.location = (0, y0, 0)
        set_visible(meshes, 1, False)
        set_visible(meshes, int(f_start) - 1, False)
        set_visible(meshes, int(f_start), True)
        direction = -1
        key_camera(bpy.context.scene.camera, frames, (-13.5, -30.0, 6.8), (-10.5, -25.5, 7.4), (0, -1.6, 5.4))
    else:
        y0 = -2.0
        holder.location = (0, y0, 0)
        holder.rotation_euler = (0, 0, math.pi)
        set_visible(meshes, 1, True)
        set_visible(meshes, int(1 + (start + c["Duration"]) * fps) + 1, False)
        direction = 1
        key_camera(bpy.context.scene.camera, frames, (11.5, -27.0, 7.0), (9.0, -23.0, 7.4), (0, -1.0, 5.2))
    for t, y in ((start + t0, y0), (start + t1, y0 + direction * dist)):
        holder.location.y = y
        holder.keyframe_insert("location", frame=1 + t * fps)
    for fc in holder.animation_data.action.fcurves if hasattr(holder.animation_data.action, "fcurves") else []:
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"
    try:  # Blender 5 layered actions
        for layer in holder.animation_data.action.layers:
            for strip in layer.strips:
                for bag in strip.channelbags:
                    for fc in bag.fcurves:
                        for kp in fc.keyframe_points:
                            kp.interpolation = "LINEAR"
    except AttributeError:
        pass
    key = bpy.data.lights.new("CollectorKey", "AREA")
    key.energy, key.size, key.color = 900, 5, (1.0, 0.75, 0.75)
    kob = bpy.data.objects.new("CollectorKey", key)
    kob.location = (6 if mode == "enter" else -6, -10, 12)
    kob.rotation_euler = (Vector((0, 0, 5)) - kob.location).to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.collection.objects.link(kob)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(ROOT_DIR, "assets", "blender", f"collector_{mode}{tag}_preview.blend"))

    if "--no-render" in argv:
        return
    s = bpy.context.scene
    if stills:
        s.render.image_settings.file_format = "PNG"
        for f in stills:
            s.frame_set(f)
            s.render.filepath = os.path.join(PREVIEW, f"collector_{mode}{tag}_f{f:03d}.png")
            bpy.ops.render.render(write_still=True)
            print("[render]", s.render.filepath)
        return
    try:
        s.render.image_settings.media_type = "VIDEO"
    except (AttributeError, TypeError):
        pass
    s.render.image_settings.file_format = "FFMPEG"
    s.render.ffmpeg.format = "MPEG4"
    s.render.ffmpeg.codec = "H264"
    s.render.ffmpeg.constant_rate_factor = "HIGH"
    s.render.filepath = os.path.join(PREVIEW, f"collector_{mode}{tag}_")
    bpy.ops.render.render(animation=True)
    print("[render] video in", PREVIEW)


if __name__ == "__main__":
    main()
