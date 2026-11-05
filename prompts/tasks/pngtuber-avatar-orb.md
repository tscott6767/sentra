# PNGTuber Avatar — Sentra Core Orb — v1.0 (2026-09-13)
# status: draft
# category: task
# model: any
# tags: pngtuber,avatar,image-gen,grok,sentra-face,character-sheet
# changelog:
#   v1.0 (2026-09-13) — initial card. Grok Imagine prompt for a 4-state glowing-orb
#                      PNGTuber rig, multi-user recolourable, black-background for
#                      luminance-to-alpha extraction.
===
Design a single character sprite for a desktop PNGTuber avatar — an abstract glowing
"core orb" AI assistant named Sentra. Produce it as a four-state sheet for a talking
sprite rig. Follow every instruction below exactly.

## SUBJECT — WHAT IT IS

A floating, softly glowing orb: the physical embodiment of an AI "core". No body, no
limbs, no human features, no robot chassis.

- **Outer shell:** a shallow, translucent glass-or-energy sphere with a faint etched
  concentric ring or subtle hexagonal lattice on its surface. Thin, clean rim.
- **Inner core:** a compact, bright nucleus suspended at the centre — the brightest
  point in the entire image, warm white.
- **Eyes:** two calm, friendly glowing lights, lens-shaped or soft rounded arcs.
  They must read as *light*, not anatomy — no eyeballs, no whites, no irises, no
  eyelashes, no eyebrows.
- **Mouth:** a thin horizontal light-arc below the eyes, like a gentle smile drawn in
  light. This is the ONLY element besides the eyes that changes between states.
- **Halo (optional):** one faint, thin, tilted ring orbiting the orb. Subtle — it must
  not compete with the face.

**Mood:** calm, warm, competent, unambiguously non-threatening. A companion, not a
character. No attitude, no sarcasm, no menace.

## STYLE

- Clean, lightly-shaded 2D illustration with soft volumetric glow and gentle rim light.
- Flat, readable shapes. No heavy rendering, no textures, no photorealism, no 3D
  product-shot look.
- Soft bloom around the core and eyes; the silhouette must stay crisp.
- Uncluttered — a few strong shapes only.
- **Palette:** near-black or deep indigo glass shell; inner glow in cyan-to-violet;
  warm-white core. Single accent glow colour: **electric blue** (variable — see
  CUSTOMISATION).

## THE FOUR STATES

1. **idle** — eyes open and calm. Mouth is a short, gently upward-curving closed arc.
2. **talk** — identical to idle EXCEPT the mouth is open: a rounded oval or pill of
   light, roughly twice the height of the idle arc. Eyes unchanged.
3. **blink** — identical to idle EXCEPT both eyes are closed: two short horizontal
   light-lines or thin crescents. Mouth stays as the idle closed arc.
4. **talk_blink** — eyes closed as in blink, mouth open as in talk.

## CRITICAL RULES

- Only the **eyes** and the **mouth** may differ between the four states.
- Everything else must be identical across all four frames: same orb position, same
  scale, same rotation, same lighting, same glow intensity, same halo angle.
- The orb must sit inside the same bounding box in every frame. Do not zoom, shift,
  nudge, or re-frame. No jitter between states — the rig swaps these frames live.
- No drop shadow cast onto the background. The glow must fade smoothly into it.
- No text, labels, numbers, logos, watermarks, borders, or UI elements.
- No props, no scenery, no ground plane, no floor reflection, no background elements.

## BACKGROUND

- Pure solid black, hex #000000. Perfectly flat. No vignette, no gradient, no texture,
  no noise.
- Reason: the alpha channel will be extracted from luminance after generation, so the
  background must be genuinely black and the subject genuinely luminous.

## FRAMING

- Portrait orientation, 2:3 aspect ratio (final output will be cropped to 1152x1728).
- Subject centred horizontally.
- Subject occupies roughly the middle 55–65% of the frame height. Clear empty space
  above and below.
- At least 15% of the frame width of empty margin on each side, so the glow has room
  to fall off naturally.

## OUTPUT

Produce **one image** containing all four states as a 2x2 grid on a single black
canvas, in this exact order:

- top-left = idle
- top-right = talk
- bottom-left = blink
- bottom-right = talk_blink

All four cells must contain the identical orb at identical scale and position within
its cell. Uniform black gutters between cells.

If a 2x2 grid is not possible, then instead: generate **idle** first, save it, and
produce the remaining three as direct edits of that image — changing only the eyes
and mouth, nothing else.

## CUSTOMISATION — PER-USER RECOLOUR

This rig is shared across several household users. To create a per-user variant, keep
the artwork identical and change ONLY the accent glow colour, then re-render:

- Owner — electric blue
- Partner — emerald green
- Third party — warm amber
- Shared / neutral / unattributed — violet

State this accent colour explicitly at the start of the prompt when you want a
specific variant.
