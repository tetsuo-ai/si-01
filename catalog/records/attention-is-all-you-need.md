---
title: ATTENTION IS ALL YOU NEED: production log
summary: A lecture film in which SI-01 explains how a language model reads a sentence, worth reading for how one set carried every line of the song and how every number on screen was measured from a real model.
---

## The idea

The song is a lesson. SI-01 is the model, and she explains in order how she turns a sentence into a guess at the next word: tokens, vectors, attention, the output scores, sampling, and how she was trained.

The film needed a place for every one of those lines. We chose one: a steep walnut anatomy theatre with a glowing glass slab on its floor. The building is the model. The slab is where the words come in. Each tier is a layer, the people on a tier are attention heads, the skylight at the top is where the answer leaves, and light rising through the tiers is the signal passing up. Red light falling back down is training. Nobody lies on the slab. She takes herself apart.

## Song

The song is ours, credited to TETSUO SI, and was finished in Suno on a piano melody inspired by "Gouryella" by Gouryella. It measures 131.63 BPM and runs 321.6 seconds. The verses are spoken and the chorus is sung. The lyric sheet is on the prompts page. The sheet's numbers are GPT-3's, so they agree with each other: a 50,257-token vocabulary, 96 layers, 96 heads.

Before any picture was made we mapped the song: every word with its time, and every beat. See [/manual/song/](/manual/song/).

## The look

She is photographed here like a real woman, on 35 mm, with hard flash and warm lamplight. The first test still was the empty theatre. It became the set reference, and all 72 stills in the film carry it as their first attached picture.

She changes clothes with the lesson: a white patent surgeon's coat, a black tailcoat when she conducts, a crimson velvet jacket at the top of the theatre, and her navy greatcoat once the lyric says "the final coat I got". Her face, her bob and her cap do not change. We made a sheet for each of the first three outfits from her face sheet and one approved close photograph, and used her standing full-length sheet for the greatcoat. See [/manual/on-model/](/manual/on-model/).

## Stills

The board is 84 shots, cut on the beat at or before the first word of each line. Seventy-two of them start from a still made on GPT Image 2.5. Each prompt is the shot's own framing, then her ID block, the outfit, the cap line, the set and the look, joined in that order by one script.

An early test drew a body inside the glass slab. After that every prompt that mentions the slab says it is empty. Eight stills were made again: one where her face was too small, three crowds too wide to read, three that repeated one pose, and one where the house had to be dark and empty. The method is on [/manual/stills/](/manual/stills/) and [/manual/board/](/manual/board/).

## Motion

The 38 shots without speech were made on Seedance 2.5 as 480p drafts, with the still as the first frame. The whole film was reviewed at 480p first. Only then were the drafts finished at 1080p, each from its own draft, which keeps the motion that was approved.

The opening take failed in a useful way. Its first frame has her eyes closed, so when they opened the video model chose a colour for them, and it chose grey-green. We made an edit of the same still with her eyes open and crimson, and ran the take again with that edit as its last frame. More on [/manual/motion/](/manual/motion/).

## Singing shots

Thirty-four shots have her speaking or singing to the lens. They are MiniMax H3 at 768P: the still as Image 1 and a slice of the song's vocal stem as Audio 1. Every take was measured against the stem from the take's own audio. Thirty-two held the vocal for 95 to 100 percent of their length. Two were lower, at 92.6 and 70.2 percent, and were kept.

One defect reached a take. The stills model had put a microphone in her hand in one chorus still, and it was missed on a review sheet. The still was made again with a line saying she holds nothing, and the take was redone. See [/manual/singing-shot/](/manual/singing-shot/).

## The cut and the post

Eleven shots are 3D sequences rendered in Blender Cycles: the map of all 50,257 tokens, one pass through the stack, a flight through the attention heads, the loss landscape.

The takes carry no text. Everything written on screen is drawn in code afterwards by our own engine, and it is measured. GPT-2 XL read the sung lyric, 730 tokens of it, and its real token ids, top guesses and attention weights are what the graphics show. One of its heads puts 93.2 percent of its attention on the token that followed an earlier copy of the same word, which is why the threads in the chorus jump back. For the verse on training we trained a small GPT of our own, 51,037,184 weights for 28,000 steps, and drew its loss.

A diagram of the model stays on screen with a red dot that says where in it the lesson is. All 573 sung words are drawn, and a check counted them. See [/manual/post/](/manual/post/) and [/manual/checks/](/manual/checks/).

## What changed between versions

- The first version was complete at 480p, but its graphics were thin. The second version rebuilt them: larger type for the key words, more instruments, designed transitions.
- The opening take was made again for the eye colour.
- A pulse on the beat was found in two shots by a check and removed, because the design for this film has none.
- The final pass finished the remaining 35 Seedance takes at 1080p; three had been finished for the teaser. The lip-synced takes stayed as generated and are scaled by the cut.

## What we would do again

- Pick one place that is the idea. A set whose parts map to the subject gives every line a shot.
- Draw the meaning in code on plain footage, from real numbers, and label where each number came from.
- Say what is absent. "The slab is empty" and "she holds nothing" removed things the image model kept adding.
- Draft low, approve, then finish the same take.
- Give a take its end state when its first frame hides something.

## What we would not

- Start a take on closed eyes without a last frame.
- Read review sheets quickly. The microphone sat where two sheets met.
- Call a film done on its first full pass. The second pass of graphics is the one that was released.

## Numbers

- Runtime: 326.1 seconds, 1920 by 1080, 24 frames a second.
- 84 shots: 38 on Seedance 2.5, 34 lip-synced on MiniMax H3, 11 rendered in 3D, one of graphics only.
- 91 stills generated. 72 are in the cut.
- 112 takes generated.
- 573 sung words, all drawn on screen.
