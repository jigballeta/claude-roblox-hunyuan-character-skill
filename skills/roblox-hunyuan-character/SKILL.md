---
name: roblox-hunyuan-character
description: Turn a concept image or turnaround sheet into a rigged, textured, game-ready Roblox R15 character, made of parts. Hunyuan3D-2 shape and paint run on a Google Colab GPU (through colab-mcp); Blender 5.x runs headless for cleanup, render checks, measurement grids, the concept-coloured part split, topology, skeleton fit and audit, skinning and the parts FBX; then Open Cloud upload and Luau wiring. Use this whenever the user wants to build, rebuild, upgrade, re-rig, texture or split up a character, enemy, entity or creature model from art for Roblox. That includes "make the Collector from this sheet", "Hunyuan", "Colab GPU", "image to 3D", "skeleton misaligned", "split into parts", "texture the model" and "export to Studio", even when the user names only one step.
---

# Roblox Hunyuan character pipeline

This skill adapts the blender-creature pipeline (github.com/VynoxGames/claude-roblox-blender-skill-uiverse) to this repo. The repo's README describes scripts that the repo does not ship, so this skill supplies its own, all tested on THE COLLECTOR. It differs from the original in four ways:

- **The GPU is Google Colab.** Hunyuan3D-2 shape and paint run in a Colab notebook, either through the `colab-mcp` bridge or pasted into cells. Nothing heavy runs locally.
- **Textures are made here too.** Hunyuan3D-Paint paints the cleaned mesh. As a fallback, parts named with AssetLoader material keywords get their look in-game.
- **The character is split into parts,** coloured from the concept sheet. Each part becomes its own skinned MeshPart, which makes it easy to texture, recolour or swap.
- **It ends R15-rigged and audited, with its animation clips re-baked.** The original pipeline stops at static parts.

Conventions used throughout:

- 1 Blender unit = 1 stud.
- Front is -Y and Z is up, with the origin at the floor centre.
- The entity's right side is -X, so R15 `Right*` bones sit at -X.
- Each MeshPart is capped at 20k triangles, with at most 4 bone influences per vertex.

## Running things

- **Blender:** `D:\Blender\blender.exe -b --factory-startup --python <script> -- --key value ...`. Filter the output with `| Select-String '^\[<tag>|Error|Traceback'`.
- **Python without Blender:** `"D:\Blender\5.3\python\bin\python.exe" -I`. There is no system python and no `gh`.
- **Render paths:** Blender resolves a relative render path against the opened `.blend`, not the shell's folder. The scripts make paths absolute; do the same in anything new.
- **Run Blender jobs one at a time.** Parallel Blender jobs fight over the GPU and the files.
- **Installs:** a `uv`/`pip`/`winget` install run through the shell can land in this app's private view of `%LOCALAPPDATA%`. Install real tools through the user's terminal (`run_in_terminal`) and check the path there.
- **Script folder:** all scripts are in `.agents/skills/roblox-hunyuan-character/scripts/`. They share `rbx_common.py`.

## The pipeline

Steps 1–9 match the original nine. Steps marked ★ are this repo's additions. Keep every intermediate file under `assets/` so any step can be re-run alone.

| # | Step | Tool | Output |
|---|------|------|--------|
| 1 | **Pick view.** Crop ONE view, front or 3/4, from the sheet. A whole turnaround makes Hunyuan fuse the views. | `colab_hunyuan_shape.py --crop x0,y0,x1,y1` | `*_input.png` |
| 2 | **hy3d_shape ★ on Colab.** Hunyuan3D-2mini, background removed, floaters removed. | `colab_hunyuan_shape.py` | `<name>_raw.glb`, then download it |
| 3 | **blender_cleanup.** Join; front -Y; floor centre; scale to the height in studs; weld; decimate to about 18k tris; smooth by angle. Prints width slices. | `blender_cleanup.py --height H --out-glb` | `<name>_clean.blend` + `.glb` |
| 4 | **render_check.** Clay renders: front, back, right, left, 3/4, head and feet close-ups. Compare each with the sheet. If the model faces backwards, re-run step 3 with `--flip`. | `render_check.py` | `preview/pipeline/*` |
| 5 | **Measure.** Ortho views with a labelled stud grid. `--zoom z0,z1 --step 0.25` for detail; `--xray` on a rigged file shows the bones. | `measure_grid.py` | `*_grid_<view>.png` |
| 6 | **project_parts.** Sheet colours are read only inside each part's region; small parts are placed by exact position; a majority filter removes specks. | `project_parts.py --spec parts.json` | `<name>_parts.blend` |
| 7 | **clean_topology.** Per part: `planar` (crate, rims, soles) or `quad` (QuadriFlow, for parts that bend). Skip it if the deform check is fine. | `clean_topology.py` | `<name>_parts_topo.blend` |
| 8 | **★ Skeleton fit + audit.** Fit the R15 joints to the measured mesh and audit front and side. **Always run this. It is not optional.** | per-character skin script | audit printout + fit renders |
| 9 | **★ Skin.** Bone heat, hand/tabard rules, a rigid crate, smoothing, a limit of 4, normalize, a stray guard. | per-character skin script | `<name>_r15.blend` |
| 10 | **★ Re-bake the clips** on the new rig, then pose-check the stills. | `examples/the-collector/tools/author_collector_portal_anims.py --rig --tag` | `*_clips<tag>.json` |
| 11 | **★ Textures** (see below). | `colab_hunyuan_paint.py` → `--painted` / `--labels-from` | painted GLB |
| 12 | **export_parts_fbx.** One FBX, one skinned mesh per part, one skeleton, same origin. Fails if a part is over 20k tris or has unweighted verts. | `export_parts_fbx.py` | `assets/fbx/<name>_parts.fbx` |
| 13 | **★ Upload** with Open Cloud (group creator). | `examples/the-collector/tools/upload_collector_r15.py` pattern | asset id |
| 14 | **Wire it in.** `AssetIds.luau`, then AssetLoader, then `stylua src`, `selene src` (0/0) and `rojo build`. | | |
| 15 | **Roblox Studio.** Import, check the part colours and materials, then playtest the clips. Optional: studs. | user, in Studio | |

### Example run (THE COLLECTOR)

```powershell
$S = ".agents/skills/roblox-hunyuan-character/scripts"; $B = "D:\Blender\blender.exe"
# 3  cleanup (raw GLB from Colab)
& $B -b --factory-startup --python "$S/blender_cleanup.py" -- --in Downloads/Collector_Hunyuan_raw.glb --name CollectorHunyuan --height 10.2 --out-blend assets/blender/collector_hunyuan_clean.blend --out-glb assets/blender/collector_hunyuan_clean.glb
# 4  render check
& $B -b --factory-startup --python "$S/render_check.py" -- --in assets/blender/collector_hunyuan_clean.blend --out assets/blender/preview/pipeline --name collector
# 5  measure (whole body; then zoom where you need detail)
& $B -b --factory-startup --python "$S/measure_grid.py" -- --in assets/blender/collector_hunyuan_clean.blend --out assets/blender/preview/pipeline --name collector --views front,right
& $B -b --factory-startup --python "$S/measure_grid.py" -- --in assets/blender/collector_hunyuan_clean.blend --out assets/blender/preview/pipeline --name collector --views front,right --zoom 4.5,10.2 --step 0.25
# 6  parts from the concept sheet
& $B -b --factory-startup --python "$S/project_parts.py" -- --in assets/blender/collector_hunyuan_clean.blend --spec assets/characters/collector/parts.json --out-blend assets/blender/collector_hunyuan_parts.blend --preview assets/blender/preview/pipeline --name collector
# 8-9  fit + audit + skin (prints the audit; read it before going on)
& $B -b --factory-startup --python examples/the-collector/tools/collector_hunyuan_skin.py
# 10  clips on the new rig
& $B -b --factory-startup --python examples/the-collector/tools/author_collector_portal_anims.py -- --rig assets/blender/collector_hunyuan_r15.blend --tag _hunyuan
# 12  parts FBX (the skin step moved the mesh +0.4 Y, so the labels move with it)
& $B -b --factory-startup --python "$S/export_parts_fbx.py" -- --rig assets/blender/collector_hunyuan_r15.blend --parts assets/blender/collector_hunyuan_parts.blend --out assets/fbx/collector_hunyuan_parts.fbx --offset 0,0.4,0
```

Known-good results for this run:

- Cleanup: 17,999 tris at 6.90 × 5.12 × 10.20 studs.
- Part split, 8 parts:
  - Cloth 6,970
  - Mantle 3,459
  - Hood 2,024
  - Boots 1,993
  - CratePlanks 1,773
  - SkinHands 1,630
  - VoidFace 103
  - CrimsonRelics 47
- Export: every face matched within 0.25 studs, and all 8 meshes sit on `CollectorRig` (16 bones).

## Step 6: writing a parts spec

The Collector's spec at `assets/characters/collector/parts.json` is the worked example. Rules:

- **List parts in priority order.** The first rule that matches a face wins, and the last part is the catch-all.
- **Find each view's crop on the sheet.** Use px, top-left origin. The script finds the figure inside the crop with a per-row background estimate, because sheet backdrops are vignetted and as dark as the cloth. Check the printed `figure bbox` sizes: the four views should be about the same height. If a view is off, override it with `"bbox"`, given in crop px.
- **Regions are in studs on the cleaned model.** Read them off the step 5 grids. `ax` is |x|, which covers both sides with one rule.
- **Use colour only where it is distinctive,** such as red relics or a wood crate. Add `base_colors` (the dominant cloth greys) so near-neutral samples are rejected.
- **Place parts the sheet cannot resolve by position:** use region only, plus `"facing": [dx,dy,dz,min_dot]`. Examples:
  - the hood's void face: the recessed faces between the hood rim and the head, facing -Y
  - hands below the cuff
  - boots below the shin line
- **Thin details may not read from the sheet.** The Collector's chains are about 2 px wide on a 226 px-wide figure, so colour finds 0 faces. For those, either leave them to the paint step or measure them on the zoomed grid and give them a region.
- **Name parts after the material the game should give them.** `AssetLoader.applyEntityMaterials` keys on the name:

  | Keyword in the name | In-game material |
  |---|---|
  | `crimson` | Neon (255, 36, 68) |
  | `void` | black |
  | `chain`, `boot`, `rim` | CorrodedMetal |
  | `crate` | WoodPlanks |
  | `skin` | Concrete |
  | anything else | Fabric |

  Parts that carry a SurfaceAppearance or TextureID keep their own look.

Then look at the `*_parts_{front,right,back,left}.png` previews. Fix a part by tightening its region rather than raising `tol`.

## Steps 8–9: skeleton fit, audit and skin

Read `references/fit-audit-skin.md` before writing or changing a skin script; the Collector's is `examples/the-collector/tools/collector_hunyuan_skin.py`. In short:

- **Measure the mesh first:** width slices and the grids. Set every joint from those numbers in a FIT table. Joint heights that baked clips rely on stay where the rig has them.
- **Audit front and side, every time.**
  - Parity "inside" samples along each bone.
  - A centring check: the bone's offset from the limb's centre line, as a percentage of half the limb's thickness. Flag a bone only when it is over 30% AND over 0.15 studs.
  - Fit renders with the bones drawn over the mesh. Look at them.
- **Only accept an exception you can explain from the shape,** for example a lopsided tabard. Write the reason in the script.
- **Skinning rules worth keeping:**
  - Hands own only the hand (by distance and |x|), so a cloth flap does not follow a raised arm.
  - Crates and props are rigid on UpperTorso.
  - Limit to 4 influences, then normalize.
  - Refill any unweighted vert from the nearest non-arm bone.

## Step 11: textures

Pick one of three ways:

1. **Hunyuan3D-Paint on Colab (best look).**
   - Upload the CLEANED GLB from step 3, not the raw one, and run `colab_hunyuan_paint.py --mesh <clean>.glb --image <sheet> --crop <front view>`.
   - The paint keeps the shape and scale, so the painted GLB lines up with the parts and the rig.
   - Feed it back in two places:
     - Skin with `--painted <painted.glb>` (the skin script keeps TEX_IMAGE materials).
     - Copy the part labels onto it with `project_parts.py --in <painted.glb> --labels-from <parts.blend>`. Every part keeps the shared baked image, renamed per part.
   - Then export as usual. Run QuadriFlow (step 7, `quad`) BEFORE painting, never after: it rebuilds the surface and drops the UVs.
2. **Keyword materials (no GPU).** Upload untextured parts and let AssetLoader give each one its material and colour by name. This is good enough for a fast silhouette pass.
3. **Local bakes.** Blender procedural materials per part, baked to images. Slower, but fully local.

If the Colab GPU is not available, say so and offer option 2. Do not invent textures.

## Colab notes

- **Starting the bridge.** The bridge is the official `googlecolab/colab-mcp` server, set up in `~/.claude.json` as `colab-mcp`. To use it:
  - Its tools load in a NEW Claude session.
  - The user opens a Colab notebook with a GPU runtime and signs in to Google themselves.
  - Each run of code has a 600 s limit. Split work so no cell runs over it: model download, setup, and generation each in their own cell.
- **The Hunyuan3D API is from memory of the 2025 README.** On the first run, if an import fails, check https://github.com/Tencent-Hunyuan/Hunyuan3D-2 and fix the script.
- **Paint needs two compiled extensions,** `custom_rasterizer` and `differentiable_renderer`. The paint script builds them once per runtime, which takes several minutes.
- **Colab files vanish when the runtime resets.** Download each GLB as soon as it is made.

## Before you say it's done

- Render check and grids looked at.
- Part previews looked at.
- The audit printout read: no unexplained flags.
- The pose stills of the re-baked clips looked at.
- `export_parts_fbx` exit code 0.
- For Luau changes:
  - `stylua src` run
  - `selene src` gives 0/0
  - `rojo build default.project.json -o CursedDescent.rbxl` run
- `docs/vault/08 - Demo Checklist & Roadmap.md` updated.
- Never commit `.rbxl` files or `.env.local`.
- Studio playtest left to the user, and say so.
