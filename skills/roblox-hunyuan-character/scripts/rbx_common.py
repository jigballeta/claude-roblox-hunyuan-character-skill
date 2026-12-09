"""Shared helpers for the roblox-hunyuan-character Blender scripts (Blender 5.x, run headless).

Conventions (same as the blender-creature skill): 1 Blender unit = 1 stud, front = -Y, origin at floor centre,
Z up. Entity right = -X (Roblox R15 "Right*" bones sit at -X).
"""

import os
import sys

import bpy
from mathutils import Vector


def args():
    """Arguments after `--` as a dict: --key value / --flag."""
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out, i = {}, 0
    while i < len(argv):
        a = argv[i]
        if a.startswith("--"):
            if i + 1 < len(argv) and not argv[i + 1].startswith("--"):
                out[a[2:]] = argv[i + 1]
                i += 2
                continue
            out[a[2:]] = True
        i += 1
    return out


def load(path, name=None):
    """Open a .blend or import a .glb/.gltf/.fbx into an empty scene. Returns the mesh objects (joined if name)."""
    if path.lower().endswith(".blend"):
        bpy.ops.wm.open_mainfile(filepath=path)
    else:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        ext = os.path.splitext(path)[1].lower()
        if ext in (".glb", ".gltf"):
            bpy.ops.import_scene.gltf(filepath=path)
        elif ext == ".fbx":
            bpy.ops.import_scene.fbx(filepath=path)
        else:
            raise SystemExit(f"unsupported input {path}")
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH" and not o.name.startswith("_")]
    if name and meshes:
        return [bpy.data.objects.get(name) or meshes[0]]
    return meshes


def bounds(objs):
    pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi


def tri_count(ob):
    return sum(len(p.vertices) - 2 for p in ob.data.polygons)


def look_at(ob, target):
    ob.rotation_euler = (Vector(target) - ob.location).to_track_quat("-Z", "Y").to_euler()


def camera(ortho_scale=None, lens=50):
    cam = bpy.data.objects.new("_Cam", bpy.data.cameras.new("_Cam"))
    bpy.context.scene.collection.objects.link(cam)
    bpy.context.scene.camera = cam
    if ortho_scale:
        cam.data.type = "ORTHO"
        cam.data.ortho_scale = ortho_scale
    else:
        cam.data.lens = lens
    return cam


def clay_scene(res=(900, 1100), workbench=False, xray=0.0):
    sc = bpy.context.scene
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.view_settings.view_transform = "Standard"
    if workbench:
        sc.render.engine = "BLENDER_WORKBENCH"
        sc.display.shading.light = "STUDIO"
        sc.display.shading.color_type = "OBJECT"
        sc.display.shading.show_xray = xray > 0
        if xray > 0:
            sc.display.shading.xray_alpha = xray
        return sc
    sc.render.engine = "BLENDER_EEVEE"
    world = bpy.data.worlds.new("_W")
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.08, 0.08, 0.09, 1)
    sc.world = world
    return sc


def add_lights(center, radius):
    for loc, e in (((1.5, -2, 2.5), 4.0), ((-2, -1, 1.2), 2.0), ((0, 2.5, 1.5), 3.0)):
        bpy.ops.object.light_add(type="AREA", location=center + Vector(loc) * radius)
        light = bpy.context.object
        light.name = "_Light"
        light.data.energy = e * 30 * radius * radius
        light.data.size = radius
        look_at(light, center)


def clay_material(color=(0.32, 0.32, 0.34, 1)):
    mat = bpy.data.materials.get("_Clay") or bpy.data.materials.new("_Clay")
    mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = 0.7
    return mat


def render(path):
    path = os.path.abspath(path)  # Blender resolves relative render paths against the .blend, not the shell
    bpy.context.scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    print("[render]", path)


# Ortho view directions. "right" = the character's right side (-X), as on a turnaround sheet's RIGHT view.
VIEWS = {
    "front": Vector((0, -1, 0)),
    "back": Vector((0, 1, 0)),
    "right": Vector((-1, 0, 0)),
    "left": Vector((1, 0, 0)),
}
