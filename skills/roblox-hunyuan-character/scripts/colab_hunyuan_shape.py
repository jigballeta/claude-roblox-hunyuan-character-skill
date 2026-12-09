"""Steps 1-2 on the Colab GPU: pick the view, then Hunyuan3D-2 image -> mesh.

Run in a Colab notebook with a GPU runtime (Runtime > Change runtime type > T4/L4/A100), either pasted into a
cell or through the colab-mcp bridge. Upload the concept image first (Files pane, or google.colab.files.upload()).

    !python colab_hunyuan_shape.py --image sheet.webp --crop 30,575,300,925 --out character_raw.glb

--crop x0,y0,x1,y1 cuts ONE view out of a turnaround sheet (the front or 3/4 view gives the best shape; a whole
sheet confuses the model into fusing the views). The crop is padded to a square on white and the background
removed before generation. Download the .glb and run blender_cleanup next.

The Hunyuan3D API below follows the Tencent-Hunyuan/Hunyuan3D-2 README as of 2025; if an import or argument
fails, check https://github.com/Tencent-Hunyuan/Hunyuan3D-2 for the current names and fix this file.
"""

import argparse
import os
import subprocess
import sys

REPO = "/content/Hunyuan3D-2"


def setup():
    if not os.path.isdir(REPO):
        subprocess.check_call(["git", "clone", "--depth", "1", "https://github.com/Tencent-Hunyuan/Hunyuan3D-2", REPO])
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", "-r", f"{REPO}/requirements.txt"])
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", "-e", REPO])
    sys.path.insert(0, REPO)


def pick_view(path, crop, size=1024):
    from PIL import Image

    img = Image.open(path).convert("RGB")
    if crop:
        img = img.crop(tuple(int(v) for v in crop.split(",")))
    w, h = img.size
    side = int(max(w, h) * 1.15)
    sq = Image.new("RGB", (side, side), (255, 255, 255))
    sq.paste(img, ((side - w) // 2, (side - h) // 2))
    return sq.resize((size, size))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", required=True)
    ap.add_argument("--crop", default="")
    ap.add_argument("--out", default="character_raw.glb")
    ap.add_argument("--model", default="tencent/Hunyuan3D-2mini")
    ap.add_argument("--subfolder", default="hunyuan3d-dit-v2-mini")
    ap.add_argument("--steps", type=int, default=50)
    ap.add_argument("--octree", type=int, default=380)
    ap.add_argument("--seed", type=int, default=1234)
    a = ap.parse_args()
    setup()
    import torch
    from hy3dgen.rembg import BackgroundRemover
    from hy3dgen.shapegen import FaceReducer, FloaterRemover, DegenerateFaceRemover, Hunyuan3DDiTFlowMatchingPipeline

    view = pick_view(a.image, a.crop)
    view = BackgroundRemover()(view)
    view.save(os.path.splitext(a.out)[0] + "_input.png")
    pipe = Hunyuan3DDiTFlowMatchingPipeline.from_pretrained(a.model, subfolder=a.subfolder, use_safetensors=True)
    mesh = pipe(image=view, num_inference_steps=a.steps, octree_resolution=a.octree,
                generator=torch.manual_seed(a.seed), output_type="trimesh")[0]
    mesh = FloaterRemover()(mesh)
    mesh = DegenerateFaceRemover()(mesh)
    mesh = FaceReducer()(mesh, max_facenum=60000)  # Blender cleanup takes it to the final budget
    mesh.export(a.out)
    print(f"[shape] {a.out}: {len(mesh.faces)} faces")


if __name__ == "__main__":
    main()
