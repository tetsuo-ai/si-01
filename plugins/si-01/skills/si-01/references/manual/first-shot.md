# Your first moving shot

Turn an approved still into one take: choose the model for the shot, write the motion prompt, draft small, and judge the take in motion.

## The short version

- Start from a still you have approved. It becomes the first frame of the take.
- If nobody's lips move, use Seedance 2.5 in first-frame mode. If she sings or speaks, use MiniMax H3 with the vocal, as in [A singing shot](singing-shot.md).
- Write the prompt as one paragraph: what the frame shows, what happens in which seconds, one camera move, what stays the same, the look, the closing rules.
- Draft at 480p. Finish only an accepted draft at 1080p.
- Make one shot work before you make many shots.
- Watch the take play before you look at any frame of it. Then check frame 0 against the still, and the last frame at full size.

## Which model for which shot

| The shot | What we send it to | What we measured |
|---|---|---|
| Motion with closed lips | Seedance 2.5, first-frame mode: a 480p draft, then a 1080p final | In [NOT ABOVE YOU](https://si01.agenc.ag/films/not-above-you/) two Seedance 2.5 takes, made in reference mode with the song slice as timing, peaked at 14 to 17 pixels of movement a frame. The MiniMax H3 takes they replaced sat at 0.4 and 1.8. One later dive peaked at 69. |
| She sings or speaks on camera | MiniMax H3 at 2K, reference mode, with a slice of the vocal | It copies the vocal into the take and moves her mouth to it. Seedance sang the line again in its own timing. |
| A quiet shot with a slow move | MiniMax H3 at 2K, first-frame mode | [THE GOOD EARTH](https://si01.agenc.ag/films/the-good-earth/) sent its quiet hero shots this way. [WANTED](https://si01.agenc.ag/films/wanted/) remade 65 of its 128 slots this way, every silent shot that had only a draft; short slots came back nearly frozen. |

We run both as hosted models through ComfyUI. Any account that offers the same models will do. Another video model needs a mode that starts the take on your image, and a way to draft small and then finish the same motion at full size.

## The still is the first frame

First-frame mode starts the take on your still. Everything you checked in the still is in the first frame of the take, which is why the still is approved first.

The other modes treat the still differently. In our takes:

- Reference mode uses the still as a guide and does not pin it. One [ADA LOVE](https://si01.agenc.ag/films/ada-love/) take was given a waist-up still and came back with her full length, from farther away.
- First and last frame mode fades in whatever differs between the two frames. In NOT ABOVE YOU an empty set in the first frame and a full one in the last made a crowd fade in. Make the two frames agree, or leave the last one out.
- First-frame mode on Seedance turned her red irises into glowing eyes in WANTED until the prompt said her eyes are normal and never glow. Our motion prompts carry that line.

## How the motion prompt is written

This prompt ran on Seedance 2.5 in first-frame mode: 4 seconds, 1080p, no audio. It made the take of her striding down the engine corridor at 1:25 of ADA LOVE.

```prompt
SI-01 strides toward the camera down a narrow corridor of brass machinery, punch cards flying past her, warm gold light blazing behind her. 0-2 s: she strides forward with purpose, two steps a second, her coat-tail and its crimson lining flying, her face fierce and set, cards whipping past. 2-4 s: she keeps coming. Camera: moves backward ahead of her at chest height, keeping her framed from the waist up; her hands stay below the frame. Her red eyes stay natural, normal human eyes; no glowing eyes. Her cap stays on her head. Only ONE SI-01. She does not speak or sing; her lips stay closed. Premium 2.5D anime cinematic look exactly as in the first frame: colossal black-and-gold machinery of engraved brass, threads of white-gold light, deep black space, hard light and deep shadow. Everything keeps its shape and scale; nothing melts or morphs. No new people or objects appear. No text, no subtitles. One continuous shot with no cuts. No audio.
```

Read it in order.

- **The frame.** The first sentence says what the still already shows, so the words and the picture agree.
- **Seconds.** Ranges in whole seconds, one thing in each. Pace is a number: "two steps a second".
- **One camera.** One move for the whole take, with its height and its framing.
- **What stays the same.** The rest is locks: her hands, her eyes, her cap, one of her, closed lips, shape and scale, no new people, no text, no cuts. The look line points at the first frame and describes no new look.

Each lock is there because a take came back without it. The takes for [hello, world](https://si01.agenc.ag/films/hello-world/) include one that cut from a close-up to a medium shot by itself and one where she smiled through a line and winked. Both were made again with the fault named in the prompt.

Four habits from our films:

- Describe a camera move in camera words only. In ADA LOVE, phrases such as "wave of light" and "core brightens" added streaks and blooms to takes that were meant to be clean.
- Write a thing that must not move as a fact about what it is made of. In [CAN MACHINES THINK](https://si01.agenc.ag/films/can-machines-think/) a figure painted on a window kept blinking under "do not blink". Written as a flat painting on the glass, as still as the lead lines, it stopped.
- One continuous shot is one generation. ADA LOVE tried one camera move as three joined takes, and it read as three shots.
- Make the take longer than its slot. Events land late: in [THE GOOD EARTH](https://si01.agenc.ag/films/the-good-earth/) Seedance put events 0.2 to 1.9 seconds from the second the prompt asked for. The corridor take runs 4 seconds and the film uses 1.53 of them. [ZERO, ONE](https://si01.agenc.ag/films/zero-one/) cut on the frame where each event was measured, never on the start of the take.

## Draft small before a final

Seedance 2.5 has a draft tier at 480p, and a Draft-to-Final step that finishes an accepted draft at 1080p. The final keeps the draft's motion. CAN MACHINES THINK measured a motion correlation of .97 to .99 between the two, and all 44 finals in THE GOOD EARTH came back with the same frame counts and motion as their drafts. We enlarge a take in no other way.

For one shot the order is a draft, a look at it in motion, a new draft if the prompt needs to change, then the final. Change the wording before you change the seed.

[The kit](https://si01.agenc.ag/kit/) works the same way: `si01.py order take --quality draft` orders the draft, and `si01.py order take --final-from DRAFT` orders the final of the one you approve. Through Comfy Router or your own ComfyUI, a Seedance draft is finished from its task id, so it keeps its motion; on a route that cannot do that, the final is a new take, and the kit says so.

The corridor take above went to 1080p directly. By then a whole verse of ADA LOVE had gone through drafts and the look was holding in motion. Skip the draft only then.

Keep the first run small. ZERO, ONE ran three motion tests before its 92 takes. THE GOOD EARTH ran one MiniMax H3 test and one Seedance test before its batches, then tested two finals before it sent the other 42. A batch goes out when one shot of its kind already works.

## How to judge a take in motion

Play it at full speed, more than once, before you step through frames. A row of stills makes a dead take look fine.

Then check these.

- **Frame 0** against the still. In [THE FIRST LIGHT EVER SPOKEN](https://si01.agenc.ag/films/first-light/) every Seedance take enters the cut three frames in, past a small snap in its first frames.
- **The edges.** One of 14 MiniMax H3 takes at 2K for CAN MACHINES THINK came back as a square picture between white bars.
- **Cadence.** Step through one second of it. Each frame should differ from the one before. NOT ABOVE YOU got a take with 12 frames of motion a second in a 24 frame file. ZERO, ONE got takes with one frame in four held, and made them again.
- **Whether anything moves.** A locked-off Seedance take in THE GOOD EARTH came back with no motion at all.
- **Her.** The cap is on to the last frame. Her eyes never start to glow: in WANTED a glow began partway through a take. There is one of her, and her lips stay closed.
- **Cuts.** The take is one shot from its first frame to its last.
- **The last frame**, at full size, with the checks from [Your first still](first-still.md). A figure can change size or shape by the end of a move.
- **Where the events land.** Write down the frame. The cut needs it.

[The kit's](https://si01.agenc.ag/kit/) check measures the change between frames: `si01.py check` on a take reports frozen stretches, a choppy cadence, black frames and a jolt in the first frames, and says whether the take is long enough for its shot. Stepping through the take shows the same things. It also draws a take strip: the take at 0, 25, 50 and 75 percent and its last frame, labelled, with the frames the cut does not use marked. Look at her in every tile, the last one too.

When a take fails, name the fault in the prompt and make it again.
