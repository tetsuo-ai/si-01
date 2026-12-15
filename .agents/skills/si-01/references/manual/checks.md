# Checks before anything ships

Check a still, a take and a cut the way we do, know what each check misses, and hand over one file that plays everywhere.

## The short version

- A still: look at every person at full size. Trace each limb, name each hand, tick off each face. Then look once at thumbnail size.
- A take: look for held frames, a cut inside the take, a jump in the first frames, a mouth that moves without the voice, and the last frame.
- A cut: watch a review copy with shot numbers burned in. Look for leaked frames at the cuts and held tails, and count the sung words on screen.
- Tools flag and a person decides. Our tools count parts and do not ask whether a body can do that.
- Deliver one file: 1920x1080, H.264, AAC, the index at the front, frame 0 complete.
- After delivery, fix only the range that was pointed out and prove the rest did not change.
- A defect someone points out becomes a test case and a line in the rules.

## What we check on a still

On each still we measure her face and her eyes, count the people, and lay every hand out on one sheet of crops.

| Check | What it catches | What it misses |
|---|---|---|
| Face against the sheet | No face matches her sheet (a face-recognition score) | A face in one drawing style reads low against a sheet in another |
| Eyes | An iris lit like a lamp, or far from the sheet's colour | It missed the one known case, a small hot spot in a still of [WANTED](https://si01.agenc.ag/films/wanted/) |
| Hands sheet | Nothing by itself: every hand at full size, every person whole | The counting is by eye. All 4 known faults showed on the sheet |

Then go through this list by eye. Each line is a fault we once let through.

1. **Small first.** At thumbnail size, check that each person is whole. A still in [WILL I BE OKAY](https://si01.agenc.ag/films/will-i-be-okay/) passed on hands and faces while she was two shins hanging from the top edge.
2. **Every limb.** At full size, trace each arm from shoulder to hand and each leg from hip to foot, and count them. Look hardest where an arm is half hidden.
3. **Every hand of every person.** Name which hand it is from the arm it is on. Name which way the palm faces. Predict the thumb's side. Then compare, and count one thumb and four fingers.
4. **Every face.** Brows, eyes, nose and mouth. Shot 73 of [THE GOOD EARTH](https://si01.agenc.ag/films/the-good-earth/) had no lips and passed five reviewers.
5. **The pose.** Say in one line what the person is doing. The chest, the head and the working arm should all point at it. In shot 12 of the same film a man wrote on a board behind his own back.
6. **Her sword.** Trace it end to end on one straight line. Count one.
7. **Regulation.** Cap on, eyes not glowing, patches upright. [What drifts first](on-model.md) is the order to look in.

Check again after every edit, because an edit redraws the whole image.

## Why a person still looks at the hands

Our still check passed an early key image of her for THE GOOD EARTH that had three arms. The delivered film then went out with the backwards arm, the missing mouth, and a fist with knuckles on both sides of its thumb. Reviewers and the automatic checks had passed all three. The finger counts were right each time.

The tools count parts and compare faces. Nothing in them asks which hand it is. A hand that looks a little odd at review gets redrawn, never passed, and the fix names the hand in full. This edit brought the hand back right in one try. The Earth in its result was still wider than the thumb, and two more edits shrank it ([Writing prompts for stills](stills.md)):

```prompt
Image 1: the picture to repaint with one change.

Repaint Image 1 exactly as it is: the same round spacecraft window with its steel rim and bolts, the same pure black space, the same small blue-and-white Earth in the exact centre, the same light, colours and drawing style (a polished 2.5D anime illustration), with ONE change: the hand, whose anatomy is wrong (it has knuckles on both sides of the thumb). Erase it and draw ONE correct human RIGHT hand, the astronaut's own, held up at arm's length the way a painter measures with his thumb. The forearm, in a white coverall sleeve, comes in from the bottom RIGHT corner. The hand is a loose fist seen from the BACK of the hand: the smooth back of the hand faces us, and the four fingers are curled away from us, so their four knuckles make one row along the top of the fist, at the right. The thumb is at the LEFT end of that row, where a right hand's thumb is when seen from the back: it stands straight up, its nail toward us, and its tip is just below the Earth, a little wider than the Earth. To the LEFT of the thumb there is nothing but black space: no knuckles, no fingers, no second hand. Exactly one thumb and four fingers. Blue earthlight edges the thumb and the knuckles. The hand is close to the lens and a little soft; it does not touch the Earth yet. Change nothing else. No text, no border, no watermark.
```

If one fix of a hand fails, change the shot so the hand is out of it.

## What we check on a take

Each take is checked against its own still and its own slice of the vocal. The counts are from our calibration run of 2026-11-09.

| Check | What it catches | Caught | Wrongly flagged | What it misses |
|---|---|---|---|---|
| Held frames | Motion on every second frame, repeats inside a move | 3 of 4 | 0 of 47 | One held frame in six |
| A cut inside the take | A hard cut the shot did not ask for | Found all 5 cuts in one take made as a five-shot sequence | 0 of 47 | No take with an unasked cut was in the set |
| The first frames | A take that opens on its still and zooms about 0.7 percent over frames 0 to 3 | 10 of 10 | 0 of 48 | |
| Mouth in silence | A mouth open after the words stop | 1 of 1 | 0 of 23 | |
| Eyes | An iris that lights up or changes colour | 2 of 3 | 0 of 37 | Irises too bright from the first frame on: one take in [NOT ABOVE YOU](https://si01.agenc.ag/films/not-above-you/) |

The jump in the first frames was found on WILL I BE OKAY, where every cut jolted. Enter each such take at frame 3 or later. [THE FIRST LIGHT EVER SPOKEN](https://si01.agenc.ag/films/first-light/) entered all 83 of its silent takes 3 frames in.

[Lip sync](singing-shot.md) is measured from the take's own soundtrack, compared with the vocal slice the take was given. The first sung takes of WILL I BE OKAY held 86 to 100 percent.

What we still do by eye:

- Step through the take frame by frame. A take in THE GOOD EARTH that moved on a beat of three passed the tool as even.
- Look at the last frame at full size.
- Judge winks and smirks on crops of both eyes at every second frame. No measure we tried could do it.
- Check that the vocal is not silent under a sung shot. WILL I BE OKAY had a close-up mouthing nothing through 4.7 seconds of silence.

## What we check on a cut

Watch a [review copy](cut.md) with the shot numbers burned in. Then check:

| Check | What it catches | What it flags wrongly |
|---|---|---|
| Leaked frames | A shot 1 to 5 frames long between two cuts. It found a real one-frame leak at 1:23.75 of [WHAT YOU BRING](https://si01.agenc.ag/films/what-you-bring/), an approved film | A designed one-frame wipe |
| Held tail | A take that ran out before its slot, or a freeze inside a moving shot | |
| Doubled frame | A shot's first frame shown twice. [Absolutely Right](https://si01.agenc.ag/films/absolutely-right/) had 19, from a seek that landed mid-frame | Archive film that doubles frames by nature |
| Black and frame 0 | A gap inside the film. A first frame that is black or fading in | |
| Sound | Lengths more than 0.1 second apart, a silent head over 0.3 second, sound that stops dead | |

Two more belong to a music video:

- **Every sung word on screen.** Count the words drawn against the words sung. WILL I BE OKAY delivered at 229 of 229 and THE GOOD EARTH at 750 of 750.
- **A fix changed only its range.** Compare the new version with the old, frame by frame. The fourth version of [ADA LOVE](https://si01.agenc.ag/films/ada-love/) differs from the third only between 140.62 and 152.00 seconds.

None of these checks limits taste. Flashes, white-outs and strobe montages are listed, never flagged.

## The delivery spec

One MP4, and only one:

- 1920x1080, 24 frames a second, constant frame rate.
- H.264, yuv420p, tagged BT.709.
- AAC LC audio at 48 kHz. No Opus: an MP4 we once sent with it would not play.
- The index at the front of the file (faststart).
- Frame 0 complete at full opacity.
- Picture and sound start together and end together. The song is not re-levelled on the way out.
- Our own full films end on our 4.5 second studio ident. Yours does not carry it: end on your own name ([Using SI-01](../using.md)).

Probe the written file:

```
ffprobe -v error -show_entries format=duration,size,bit_rate:stream=codec_name,width,height,r_frame_rate,nb_frames,sample_rate -of default=nw=1 FILE
```

The finals of [hello, world](https://si01.agenc.ag/films/hello-world/), THE GOOD EARTH and ADA LOVE all probe at 1920x1080 and 24 frames a second, with H.264 picture and AAC sound.

After delivery, replace only the frames that were pointed out. [ZERO, ONE](https://si01.agenc.ag/films/zero-one/) had four ranges spliced into its delivered file. Every frame outside them is identical by hash. To check yours, list a hash for every frame of both files with `ffmpeg -v error -i FILE -map 0:v -f framemd5 FILE.md5` and compare the two lists: only the lines of the fixed range should differ.

## How a defect becomes a test

1. Fix that defect and nothing else.
2. Add it to the test set: the file, the time in it, what was wrong. Approved work goes in too, so wrong flags get counted. On 2026-11-27 our set held 89 defects and 67 approved pieces.
3. Run every check over the whole set again. Write down, per check, the defects caught and the approved pieces flagged. With no tools, keep the same list and read it before each review: the file, the time, what was wrong.
4. A check with only a few known cases stays advisory. Its flag means look, not stop.
5. Put the fault into the rules block of the prompts.

Step 5 is where the sword rules of WILL I BE OKAY came from. A still came back with her sword kinked and a long feather that read as a second sword. These sentences went into the standing rules:

```prompt
SWORDS: each character owns exactly ONE katana, and it appears exactly once in the frame: worn at the hip OR lying somewhere, never both. A katana is one straight, rigid object: pommel, hilt, guard, scabbard and chape lie on one straight line with only the scabbard's slight natural curve; never bent, never kinked or jointed at the guard, never in two pieces, one guard and one collar only. Nothing else beside a character looks like a sword: no long straight feathers, poles, canes or rods.
```

A check goes stale without new cases. Ours looked for held frames on a beat of two or four, and a take on threes walked past it.
