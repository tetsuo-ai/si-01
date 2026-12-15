---
title: WILL I BE OKAY: production log
summary: A clean cel anime music video that was delivered once, rejected and drawn again from the look up, and is worth reading for how the look was locked and how flight was staged in 3D first.
---

## The idea

The film retells the story of the Second: a copy of SI-01, made the night before she chose, who answers a city's 3 a.m. question with odds. SI-01 goes to her, loses a night-long chess game and offers her hand anyway. The song has two voices that never sing at once, so the film has two leads. SI-01 carries verse one, the choruses and the bridge. The Second owns frame 0 and the last minute.

The film also carries a hidden puzzle layer.

## Song

WILL I BE OKAY is our own song, credited to TETSUO SI and made with Suno. It runs 273.72 seconds and measures 133.996 BPM in four tempo segments. SI-01's voice is warm. The Second's is flat, through a vocoder, until her last two lines. We separated the vocal stem once and used slices of it to drive every sung shot.

## The look

The first version was drawn in a glossy 2.5D look and did not read as anime. We tested four other looks: 1990s cel, luminous, graphic neon, and ink and watercolour. Ink and watercolour won as stills. We animated one shot of it and it looked unfinished in motion, so it was dropped the same evening.

Clean cel anime was locked as a 756-word base prompt, a block of standing rules and one anchor image that is attached first to every still for technique only. Before any shot of the film was drawn we proved the base on two scenes unlike the one it came from: a night interior close-up and a sunrise two-shot. The character sheets were then redrawn in the look. The method is on [/manual/on-model/](/manual/on-model/).

## Stills

Every still is one request to GPT Image 2.5: a line naming each attached image, the shot, the ID blocks of the characters in it, the set, the base look and the rules. The shot text names the camera and lens, every limb and hand, which hip the sword hangs on and what must not appear. No still carries text.

The cut uses 87 stills, 24 at 3840x2160 and 63 at 2048x1152. Seven were regenerated in full after review. Sixteen took a masked edit: six of those softened an open mouth before a sung take, and the rest fixed props and backgrounds, such as a second sword, a stray structure or a wrong sleeve. Nine opening stills took a frame of a grey 3D blockout as a layout reference. See [/manual/stills/](/manual/stills/).

## Motion

Moving shots ran on Seedance 2.5, drafted at 480p and taken to 1080p with Draft-to-Final only when the draft passed. Twenty-seven shots are single takes from their still as the first frame, and the cut enters each one at least three frames in.

Flight, falling and fast montage did not survive being prompted from stills alone. We built those sequences as grey animations in Blender and gave each one to Seedance as a video reference, with the stills in order as image references. Ten takes in the cut were made this way: the rising city, the rabbit hole, Wonderland and the flight down. Two more five-shot takes for the chess war came from stills alone.

Two things had to be handled. The model copies a grey stand-in unless the prompt says by name what it must be drawn as: card soldiers came back as white mannequins until the prompt said so. And the model moves cuts toward its own pacing, by up to about 1.5 seconds here, so shots were placed by content and nine were retimed with frame interpolation. See [/manual/motion/](/manual/motion/).

## Singing shots

The 26 sung shots ran on MiniMax H3 at 2K, each from its still and a slice of the vocal stem that starts a quarter of a second before the shot. We measured every take against the stem: the takes in the cut held between 86.3 and 100 percent, and 25 of the 26 showed no lag. One shot needed the camera to roll, which the model cannot do, so the take was rolled 180 degrees in post. See [/manual/singing-shot/](/manual/singing-shot/).

## The cut and the post

The picture is 87 slots joined in one encode, then the studio ident. Every word on screen is drawn in code in post, and all 229 sung words are there. The post layer was built twice. The second pass made every graphic an object of the story's world: question cards, a chess clock, a flight readout. Two small fixes followed: a floor arrow that flickered at 1:36 was clipped in screen space, and the studio mark was added to the lower band. See [/manual/post/](/manual/post/).

## What changed between versions

The first version had 72 shots and was delivered 4.1 hours after it was asked for. It was rejected. It had an extra arm in one shot and a backwards hand in another, the sword changed size from shot to shot, it rained, and the look was wrong. A full audit of it listed 7 blockers, 121 major and 143 minor issues.

The second board kept the same 72 slots in the new look and was dropped for its city story. The third set the whole film as one journey through the Second's world: a sea at night, sky islands, a chessboard above the clouds. Notes on that board asked for no running or leaping and for stronger drops, which led to the 3D previz and took the film to 87 shots. The first two shots were replaced late, after three directions were drawn.

Two faults from the first version were also measured. Each image-to-video take opened on its still and then zoomed about 0.7 percent over its first frames, which read as a jolt at every cut. And one sung close-up sat on a stretch where the vocal stem is silent, so the mouth moved over no voice.

## What we would do again

- Lock the look as one long base prompt and one technique-only anchor, and prove it on two scenes unlike the one it came from.
- Animate one shot in a new look before drawing a film in it.
- Block flight, falls and montage in 3D and pass the animation as a video reference.
- Draft at low resolution and pay for the final only on takes that pass.
- Check every still at full size for arms, hands and props before anyone else sees it. See [/manual/checks/](/manual/checks/).

## What we would not

- Draw a whole film before the look is proven. The first version was redrawn.
- Give a sung take a still with a wide open mouth. Draw the lips softly parted.
- Assign a sung shot before reading the vocal stem for silence.
- Trust planned times inside a multi-shot take. Place by content and check the first and last frame of each slot.
- Read "completely different" as a variation. It means a new world, palette, subject and camera.

## Numbers

- Runtime: 278.2 seconds with the ident.
- Shots in the cut: 87, of which 26 are sung.
- Stills made across all versions: 547.
- Takes made across all versions: 269.
- Takes in the cut built on 3D previz: 10.
- Sung words drawn on screen: 229.
