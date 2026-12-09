"""Step 11 (texture) on the Colab GPU: Hunyuan3D-Paint the CLEANED mesh from the concept image.

Paint the mesh that came out of blender_cleanup (exported as .glb), not the raw Hunyuan mesh: the cleaned one is
already scaled, centred and decimated, so the painted copy lines up face-for-face with the part split and the
rig (project_parts --labels-from / collector_hunyuan_skin --painted pick it up from there).

    !python colab_hunyuan_paint.py --mesh character_clean.glb --image sheet.webp --crop 30,575,300,925 \
        --out character_painted.glb

Needs the shape setup (colab_hunyuan_shape.py clones the repo) plus the two compiled CUDA extensions; this
script builds them on first run (several minutes). Paint renders several views, so give it the front view crop.

API names follow the Tencent-Hunyuan/Hunyuan3D-2 README as of 2025; if an import fails, check the repo's
current README (texgen moved between releases) and fix this file.
"""

import argparse
import os
import subprocess
import sys

from colab_hunyuan_shape import REPO, pick_view, setup


def build_extensions():
    marker = f"{REPO}/.paint_built"
    if os.path.exists(marker):
        return
    for sub in ("hy3dgen/texgen/custom_rasterizer", "hy3dgen/texgen/differentiable_renderer"):
        subprocess.check_call([sys.executable, "setup.py", "install"], cwd=f"{REPO}/{sub}")
    open(marker, "w").close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mesh", required=True)
    ap.add_argument("--image", required=True)
    ap.add_argument("--crop", default="")
    ap.add_argument("--out", default="character_painted.glb")
    ap.add_argument("--model", default="tencent/Hunyuan3D-2")
    a = ap.parse_args()
    setup()
    build_extensions()
    import trimesh
    from hy3dgen.rembg import BackgroundRemover
    from hy3dgen.texgen import Hunyuan3DPaintPipeline

    view = BackgroundRemover()(pick_view(a.image, a.crop))
    mesh = trimesh.load(a.mesh, force="mesh")
    pipe = Hunyuan3DPaintPipeline.from_pretrained(a.model)
    painted = pipe(mesh, image=view)
    painted.export(a.out)
    print(f"[paint] {a.out}: {len(painted.faces)} faces (input {len(mesh.faces)})")


if __name__ == "__main__":
    main()
