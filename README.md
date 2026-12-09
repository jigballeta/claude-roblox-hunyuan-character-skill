# Claude Roblox Hunyuan Character Skill

A Claude skill that turns a concept sheet into a **rigged, textured, game-ready Roblox R15 character made of parts**.
Hunyuan3D-2 runs on a free **Google Colab GPU**. Claude does everything else in Blender, headless: cleanup, checks,
measuring, the part split, the skeleton fit and audit, skinning, animation clips, textures and the FBX export. The
result goes into Roblox Studio.

![Concept sheet to Roblox model](docs/img/banner.jpg)
<sub>Banner artwork by UIverse, from the original skill this one builds on.</sub>

| Skill | What it makes |
|---|---|
| [`roblox-hunyuan-character`](skills/roblox-hunyuan-character/SKILL.md) | A concept sheet becomes an R15-rigged Roblox character split into skinned MeshParts (cloth, mantle, hood, chains, boots, crate, hands, glow…). Each part is under 20k triangles, and every part shares one skeleton and one origin. The animation clips are re-baked on the new rig. Output: one FBX, ready for Studio. |

![Worked example: THE COLLECTOR split into parts](docs/img/collector/06_parts_front.png)

## Contents

- [What's different from the original](#whats-different-from-the-original)
- [What you need](#what-you-need)
- [Install](#install)
- [Quick start](#quick-start)
- [How it works](#how-it-works)
- [The steps in detail](#the-steps-in-detail)
- [Rules for a clean model](#rules-for-a-clean-model)
- [Worked example: THE COLLECTOR](#worked-example-the-collector)
- [FAQ](#faq)
- [Credits](#credits)

## What's different from the original

This skill builds on UIverse's [`blender-creature`](https://github.com/VynoxGames/claude-roblox-blender-skill-uiverse) skill and keeps its nine steps. It changes five things:

| | Original | This skill |
|---|---|---|
| **GPU** | Local NVIDIA card, 8 GB+ (Hunyuan3D WinPortable) | **Google Colab GPU**, through the `colab-mcp` bridge or pasted cells. No local GPU needed. |
| **Blender** | Live Blender via the Blender MCP connector | **Headless Blender 5.x** scripts. Nothing to keep open. |
| **Textures** | Colour the parts by hand in Studio | **Hunyuan3D-Paint on Colab** paints the cleaned mesh, and the part labels follow it. Parts can also be named for Roblox materials. |
| **Parts** | Static parts for props and blocky models | **Skinned parts on one R15 rig**, with hand-traced routes and a "raised detail" test for thin wrapped details like chains. |
| **Rig** | (none) | **R15 skeleton fit with a mandatory audit** (front and side), skinning rules, re-baked animation clips, and an Open Cloud upload. |

## What you need

- **Claude Code** (desktop app or CLI).
- **Blender 5.x.** The scripts run it headless (`blender -b --factory-startup --python …`). Everything here was made on Blender 5.3.
- **A Google account for Colab** with a GPU runtime (T4 or better). Optional: the official [`colab-mcp`](https://github.com/googlecolab/colab-mcp) server, so Claude can run the notebook cells itself.
- **Roblox Studio.** Optional: the Roblox Studio MCP (`StudioMCP.exe`) so Claude can colour the imported parts.
- **No Pillow, no local GPU.** The grids and renders are all drawn inside Blender.

## Install

```powershell
git clone https://github.com/jigballeta/claude-roblox-hunyuan-character-skill.git
New-Item -ItemType Directory -Force "$HOME\.claude\skills" | Out-Null
Copy-Item -Recurse -Force claude-roblox-hunyuan-character-skill\skills\* "$HOME\.claude\skills\"
```

Optional MCP servers go in `~/.claude.json` under `mcpServers`. Restart Claude Code afterwards.

```json
"colab-mcp":     {"type": "stdio", "command": "<path to uvx.exe>", "args": ["git+https://github.com/googlecolab/colab-mcp"]},
"Roblox_Studio": {"type": "stdio", "command": "cmd.exe", "args": ["/c", "cd /d %LOCALAPPDATA%\\Roblox && .\\mcp.bat"]}
```

## Quick start

1. Make a concept sheet: front, side, back and 3/4 views, ideally with a parts breakdown.
2. Open a Colab notebook with a GPU runtime and sign in to Google.
3. In Claude Code, drop in the sheet and say:

   ```
   /roblox-hunyuan-character Make this into an R15 Roblox character in parts. Use the Colab GPU for
   Hunyuan. Audit the skeleton before skinning and show me check renders before you export.
   ```

4. Claude generates the shape on Colab, then cleans, measures and splits it, fits and audits the skeleton, skins it and
   exports `<name>_parts.fbx`.
5. In Roblox Studio, use **File → Import 3D**. The parts are already named for their materials.

## How it works

![Pipeline](docs/img/pipeline.jpg)
<sub>Pipeline diagram by UIverse.</sub>

```
concept sheet --> Hunyuan3D-2 shape (Colab GPU) --> raw mesh
                                                       |
Blender (headless): cleanup -> render check -> measure grid -> parts -> topology
                    -> skeleton fit + AUDIT -> skin -> re-bake clips
                    -> textures (Hunyuan3D-Paint on Colab) -> parts FBX --> Open Cloud --> Roblox Studio
```

**Who makes what:** Hunyuan3D makes the base shape and the painted texture. Claude does the rest: orientation, scale, parts, the rig and its checks, skinning, animation and export.

## The steps in detail

Steps 1–9 follow the original. The ★ steps are new.

1. **Pick one view** (`colab_hunyuan_shape.py --crop`). Front or 3/4 only. A whole sheet makes the AI fuse the views.
2. **★ Shape on Colab** (`colab_hunyuan_shape.py`): Hunyuan3D-2mini with the background removed and floaters cleaned up.
3. **Clean up** (`blender_cleanup.py`): one object, front -Y, on the floor, scaled in studs, welded and decimated (about 18k tris). It prints the body widths at each height.
4. **Check** (`render_check.py`): front, back, both sides, 3/4, head and feet.

   ![Render check](docs/img/collector/02_render_check.png)

5. **Measure** (`measure_grid.py`): orthographic views with a labelled stud grid. `--zoom` gives detail, and `--xray` shows the bones.

   ![Measure grid with bones](docs/img/collector/03_measure_grid_bones.png)

6. **Parts** (`project_parts.py`):
   - Colours from the sheet only count inside each part's box.
   - Small parts are placed by position.
   - ★ `facing`, `path` and `raised` rules place details the sheet is too coarse for, such as a recessed face or chains wrapped round the body.
   - Each part is named for the Roblox material it should get.

   ![Parts, back](docs/img/collector/07_parts_back.png)

7. **Clean topology** (`clean_topology.py`): planar or QuadriFlow quads, one part at a time.

   ![Topology before and after](docs/img/topology.jpg)
   <sub>Topology example by UIverse.</sub>

8. **★ Skeleton fit and audit.** Set every R15 joint from the measurements. Audit front and side: is each bone inside the limb, and how far off centre? Then look at the X-ray fit renders. **This step is never skipped.** See [`fit-audit-skin.md`](skills/roblox-hunyuan-character/references/fit-audit-skin.md).

   ![Skeleton fit, side](docs/img/collector/05_skeleton_fit_side.png)

9. **★ Skin:**
   - bone heat
   - hands own only the hand
   - rigid props
   - smooth weights
   - at most 4 influences per vertex
   - normalize
   - no vertex left unweighted
10. **★ Re-bake the animation clips** on the new rig, then look at stills from the extreme frames.

    ![Claim clip on the new rig](docs/img/collector/08_claim_clip.png)

11. **★ Textures:** paint the cleaned mesh with Hunyuan3D-Paint on Colab (`colab_hunyuan_paint.py`), then copy the part labels onto the painted copy. Without a GPU, the material-keyword names alone still give each part a look.
12. **Export** (`export_parts_fbx.py`): one FBX, one skinned mesh per part, one skeleton, same origin, 1 unit = 1 stud. It fails if a part is over 20k triangles or has unweighted vertices.
13. **★ Upload** with Open Cloud, then wire the asset into your game.
14. **Roblox Studio:** import and colour the parts. Optional: studs with `roblox_studs.luau` (by UIverse).

## Rules for a clean model

- **One clean view in, the whole sheet for checking.**
- **Bad shape? Change the seed, not the sculpt.**
- **Colour areas always get a box.** AI concept art has rim light and glow that look like colours.
- **Thin details by position.** Chains about 2 px wide on a sheet can't be read by colour, so trace them on the grid.
- **Always audit the skeleton** front and side before skinning. A misfit rig bends cloth at the wrong height.
- **Under 20k triangles per part, at most 4 bone influences per vertex.**
- **Paint the cleaned mesh, not the raw one.** It then lines up with the parts and the rig.
- **Hunyuan makes one fused shell.** Part borders can only follow its triangles, so painted textures give softer edges than a face split. For new characters, consider generating each part on its own from the sheet's parts panel.

## Worked example: THE COLLECTOR

An entity from the Roblox horror co-op game *CURSED DESCENT*. All files are in [`examples/the-collector`](examples/the-collector):

- the concept sheet
- `parts.json`, including the traced chain routes
- the 9-part skinned FBX
- the re-baked clips
- the character's skin, clip and upload scripts

| Raw Hunyuan shape | Zoomed measure grid | Parts |
|---|---|---|
| ![](docs/img/collector/01_raw_hunyuan.png) | ![](docs/img/collector/04_measure_zoom.png) | ![](docs/img/collector/06_parts_front.png) |

Known-good numbers:

- Cleaned: 17,999 tris at 6.90 × 5.12 × 10.20 studs.
- Parts:

  | Part | Triangles |
  |---|---|
  | Cloth | 6,073 |
  | Mantle | 3,031 |
  | RustedChains | 1,945 |
  | Hood | 1,876 |
  | CratePlanks | 1,776 |
  | SkinHands | 1,630 |
  | Boots | 1,518 |
  | CrimsonFace | 103 |
  | CrimsonRelics | 47 |

- Export: every face matched within 0.25 studs, and all parts are on one 16-bone rig.

The original skill's bear example is kept in [`examples/voxel-bear`](examples/voxel-bear) for comparison.

![Before and after](docs/img/before_after.jpg)
<sub>Bear before/after by UIverse.</sub>

## FAQ

**Do I need an NVIDIA GPU?** No. Hunyuan runs on Colab, and Blender works on any PC.

**Is the shape made by AI?** Yes. Hunyuan3D-2 makes the base shape and the painted texture. The rig, parts and checks are done by Claude in Blender.

**Why is a part's edge jagged?** Hunyuan's mesh is one fused shell, so a part border can only follow its triangles. Paint the texture (step 11) or generate that part separately.

**The Colab script fails on import?** The Hunyuan3D API moves between releases. Check the [Hunyuan3D-2 README](https://github.com/Tencent/Hunyuan3D-2) and fix the import in the script.

## Credits

- **Original skill, pipeline structure, banner, diagrams, the bear example and the studs scripts:** [UIverse](https://github.com/VynoxGames/claude-roblox-blender-skill-uiverse) ([YouTube](https://youtube.com/shorts/sj1EwVDSpn8) · [Discord](https://discord.com/invite/FtJFz6UGQX)). Used under MIT; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
- **Image-to-3D and texture painting:** [Hunyuan3D-2](https://github.com/Tencent/Hunyuan3D-2) by Tencent (Tencent Hunyuan Community License; check it before commercial use).
- **[Blender](https://www.blender.org)** and its built-in QuadriFlow remesher.
- **[Google Colab](https://colab.research.google.com)** and [colab-mcp](https://github.com/googlecolab/colab-mcp).

## Author

Made by **jigballeta** with Claude. © 2026 jigballeta. All rights reserved, except the UIverse files listed in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md), which remain under their MIT license.
