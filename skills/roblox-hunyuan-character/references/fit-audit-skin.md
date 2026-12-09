# Skeleton fit, audit and skin (steps 8–9)

The worked example is `examples/the-collector/tools/collector_hunyuan_skin.py`. For a new character:

1. Copy that script to `tools/<name>_hunyuan_skin.py`.
2. Change its paths, the FIT table, the REGION lambdas and the rigid-prop box.
3. Keep the order of steps the same.

The skin step is per character because the rules depend on the body (a tabard, a backpack, long sleeves).

## Why the audit is mandatory

On the Collector, the user saw by eye that the skeleton was misaligned: the bones were 0.4–0.7 studs off in the legs, spine, head and hands. Bone heat had happily weighted the mesh to bones that were in the wrong place. The animation clips then bent the cloth at the wrong heights.

The rule since then: **measure before you fit, and audit front and side before you skin.** This holds even when the change looks small.

## 1. Measure

- **Width slices.** `blender_cleanup.py` prints them. The x/y extent at each height gives the shoulders, the hip spread, the knees and the hand positions.
- **Grids.** Use `measure_grid.py --views front,right`, then `--zoom` on the hands, feet and head with `--step 0.25`.
- **Centre lines.** For each limb, take the mid-point of its cross-section at a few heights. Use the bbox middle, not the vertex mean: a cloth flap pulls the mean sideways.

## 2. FIT table

Give the joints in world studs: `"Bone": ((head x, y, z), (tail x, y, z))`.

- **Mirror Left from Right** (x → -x) unless the model is truly asymmetric.
- **Keep the joint heights the baked clips depend on.** For the Collector these are hip 3.98, knee 1.99 and ankle 0.85, because foot-plant maths in the clip authoring uses the leg lengths. Move only x and y.
- **Shift the whole mesh, not the bones, when it is offset from the rig's leg line.** The Collector uses `SHIFT_Y = 0.4`. Pass that offset to `export_parts_fbx.py --offset` later.
- **Fit the edit bones with their roll kept,** so the R15 joint axes stay what Roblox expects.

## 3. Audit (print it, read it)

- **Inside test.** Ray parity on two axes at 7 samples per bone. It is unreliable where shells overlap, such as a cuff over a hand, so do not trust it alone.
- **Centring test.** For each sample, find the mesh's extent across the limb: its x span from the front, its y span from the side. Restrict this to that limb's REGION:
  - torso: |x| < 1.3, in front of the crate
  - arms: |x| > 1.75
  - hand: |x| > 1.98, so the tabard is excluded
  - legs: 0.15 < |x| < 1.95

  Report the offset as a percentage of half the thickness. Flag a bone only when it is **over 30% AND over 0.15 studs**. If a region has no back surface (a crate behind it), clamp to the crate's front plane.
- **Overlay renders.** X-ray ortho, front and side, with the bones as red sticks and the joints as yellow balls. Look at them every time.
- **Explained exceptions only.** Write the reason in the docstring, for example "RightUpperLeg x reads 33% because the tabard is lopsided; the mirrored bone reads 6%". An exception you cannot explain means the fit is wrong.

## 4. Skin

1. ARMATURE_AUTO (bone heat). Then fill any vertex that has no weights from its nearest bone segment.
2. **Hands own only the hand.**
   - Below the wrist, arm and hand weights survive only for verts with |x| > 1.98, above the knuckle floor, and within 0.75 studs of the hand bone.
   - Freed verts go to the nearest NON-arm bone.
   - Without this rule, a tabard or skirt flap follows the raised arm in the Claim clip.
3. **Rigid props.** A crate, backpack or canister gets 100% on one bone (UpperTorso). Lock it before smoothing and again after.
4. Smooth the weights (0.5 strength, 2 passes).
5. Limit to 4 influences, which is Roblox's cap.
6. Normalize all.
7. Strip any weights on the root bone.
8. Run a stray-vert guard: any vert whose top bone is far from it goes to its nearest bone.
9. Check that 0 verts are unweighted.

## 5. Deform check

Re-bake the clips with `examples/the-collector/tools/author_collector_portal_anims.py --rig <new.blend> --tag <_name>` and look at the stills at the extreme frames: the grab, the stomp and the raised arm. Things to look for:

- cloth following the wrong limb
- the crate bending
- the claw missing its target, by comparing the printed grab point with the target height

The Collector's remaining known issue is a small mantle stretch when the arm is fully raised. That is acceptable for its silhouette.

## Painted meshes

`--painted <glb>` skins the Colab-painted copy in place of the clean blend. It has the same shape and scale, plus UVs and an image material. The script keeps materials that use TEX_IMAGE and gives clay only to untextured ones.
