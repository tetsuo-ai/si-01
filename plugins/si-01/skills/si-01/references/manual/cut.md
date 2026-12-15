# The cut

Assemble takes on the song's clock, cut on measured beats and events, review with shot numbers, replace only what was flagged, and deliver.

## The short version

- One clock for everything: seconds of the song, on a 24 fps grid.
- The song is never re-timed. Takes bend to it.
- Cut on beats and drops measured from the audio, and put each take's event frame on its hit.
- Frame 0 is complete at full opacity. Enter every Seedance take a few frames in.
- No slivers: nothing a few frames long unless it is a flash you meant.
- Every review copy has shot numbers burned in.
- After delivery, replace only the flagged range and prove the rest did not change.

## One song clock

Song time is the only clock: seconds on the song file. [The board](board.md), the takes, the sung words and any graphics are all placed in it. The film runs at 24 frames a second, so frame f shows song time f / 24 and every shot boundary is a whole frame.

Measure the song before you cut, as [The song](song.md) describes: the tempo, the first beat, the bar lines, the onset of each sung word, the drops. [ZERO, ONE](https://si01.agenc.ag/films/zero-one/) measured 127.985 BPM, a first beat at 0.289 seconds and at most 5 ms of drift against a steady grid. Check the word times against the vocal stem by ear, because repeated lines break automatic alignment: three lines of [THE FIRST LIGHT EVER SPOKEN](https://si01.agenc.ag/films/first-light/) were placed by hand.

Each take records the song second of its first frame. A sung take was made from a slice of the vocal, so it sits where that slice sits. Line the take's own sound up with the song and the lips follow.

Seek by frame, not by a rounded time. In [WHAT YOU BRING](https://si01.agenc.ag/films/what-you-bring/) a seek that landed inside a frame dropped it and repeated the next one. Eight shots opened on a doubled frame, six of them one frame late on her voice.

## The song is never re-timed

The song's timing is never changed. On hello, world the audio in the final file sat 0.01 ms from the master, and on WANTED the music lag was 0 samples. Three films (WANTED, Absolutely Right, NOT ABOVE YOU) lay sound effects or a remaster over the song; none of them moves it. When a take and the song disagree, the take changes.

- Trim it, or enter it later.
- Drop frames to speed up a silent take. One take in ZERO, ONE runs at three times its speed, every third frame kept, so that a whole curtain of sunlight falls inside the shot on the drop at 94.04 seconds.
- Leave the speed of a sung take alone. Its lips are locked to the vocal.

## Cuts on the song's own beats

Section labels are guesses. Find the drops on the stems: a drop is where the drums and the bass come back after a break. The stems of [NOT ABOVE YOU](https://si01.agenc.ag/films/not-above-you/) put drops at 14.82, 44.11 and 102.69 seconds and the biggest at 175.01, and showed no jump at 0:51, where the chorus was labelled. Shot boundaries sit on bar lines or on the onset of a sung line. Keep the bar before a drop still.

Then place the events. A take does not do things when its prompt says: see [Writing prompts for moving shots](motion.md). This prompt from ZERO, ONE asks a light to go dark at 0.4 seconds.

```prompt
SCENE CONTEXT
The first frame is the shot. Close shot of an orange pendant switch hanging on its short black strap from black-gloved fingers at the top edge, against blue sky and sea: its yellow-and-black striped guard shut, its ring of light white.

ACTION
0-0.4s: the white ring of light flickers: dim, bright, dim. At 0.4s: it goes DARK and stays dark for the rest of the take; no glow returns. 0-4s: the pendant turns slowly on its strap in the sea wind, a quarter turn one way and back; the gloved fingers hold still; the sea glitters behind. The striped guard stays shut.

CAMERA
The camera is locked off and does not move. One continuous take; the camera does not cut.

POSITIVE LOCKS
The drawing stays exactly as in the first frame, from the first frame to the last: premium 2.5D anime with soft painterly three-dimensional shading and glossy materials; never photoreal, never flat cel; the colours and the light stay as they are unless the action changes them. Fluid animation: every frame is a new drawing, no held frames, no stepping.
Every person keeps the face, hair and clothes of the first frame. Nobody speaks or sings; mouths stay closed or barely parted.
After 0.4 seconds the ring of light never lights again. Nothing else changes: the guard stays shut, the gloved fingers do not move, and the pendant does not swing toward the lens.
Nothing that is not in the first frame or named above enters the picture: no new people, no new vehicles, no text, letters or numbers appearing, no subtitles, no logos. One continuous take; the camera does not cut.

SOUND: none needed; the film's music plays over this clip. No subtitles, no on-screen text.
```

Seedance 2.5 Draft at 480p from a first and a last still, 4 seconds. The ring went dark at 1.5 seconds. The take enters the film 27 frames in, which puts the dark frame on film frame 3285, the frame where the on-screen graphics of that film end.

Nine takes in ZERO, ONE have measured in-points, from 0.83 to 1.79 seconds in. The method:

1. Step through the take and note the frame where the event happens. Counting the pixels of the changing colour in that part of the picture, frame by frame, finds the same frame.
2. Set the in-point so that frame falls on the hit.
3. Leave 8 to 10 frames after the event before the cut.

[THE GOOD EARTH](https://si01.agenc.ag/films/the-good-earth/) was timed the same way: a touch on the drop, a stroke of chalk on the band's entry, a shutter on the cut to the real photograph.

## Frame 0 and the first frames of a take

Frame 0 of the film is the thumbnail: complete, at full opacity, with no fade in. Pull it from the finished file and judge it as a still.

```
ffmpeg -i film.mp4 -frames:v 1 frame0.png
```

No Seedance take is entered on its own first frame. A Seedance 2.5 first-frame take opens on the input still and then zooms in by about 0.7 % over frames 0 to 3. The first delivery of [WILL I BE OKAY](https://si01.agenc.ag/films/will-i-be-okay/) entered all 45 of its finished takes at frame 0, and every cut jolted. Rebuilding those first frames took the spring from 0.39 % to 0.02 %. [The kit](https://si01.agenc.ag/kit/) skips them instead: `si01.py check` on a take finds the jolt and names the frame to enter on, and `si01.py cut` plays each take from its shot's `enter` frame in film.json. THE FIRST LIGHT EVER SPOKEN entered every draft three frames in.

## No slivers at cuts

A sliver is 1 to 5 frames of a neighbouring shot. It reads as a flicker. A reel cut from [WANTED](https://si01.agenc.ag/films/wanted/) footage had 16 of them, each from an in-point placed 0.05 to 0.4 seconds before a cut in the source. The first full cut of ZERO, ONE had a 4-frame black beat at 30.12 seconds, and the shot before it now carries on through.

- Get the cut list of anything you reuse, and keep each piece inside one shot.
- Check the first and last frames of every slot. A take that opens on broken frames is cut from its first clean frame.
- Before delivery, list every shot under 0.6 seconds and keep only the flashes you meant.

A scene-change detector prints the cut times of a finished file.

```
ffmpeg -i film.mp4 -vf "select='gt(scene,0.3)',showinfo" -an -f null -
```

## Review copies with shot numbers

Notes come by shot number. Every cut, section preview and review reel has the shot number burned into the top left of each shot, large, the number only. The review cuts of [CAN MACHINES THINK](https://si01.agenc.ag/films/can-machines-think/) carried them, and ZERO, ONE, THE GOOD EARTH, WILL I BE OKAY and WHAT YOU BRING each have a numbered copy beside the clean file. The clean file is for the delivered film only.

## Replacing only the range that was flagged

A finished film is mostly approved frames. A fix touches the frames that were flagged and no others.

- In WANTED the ident at the end was replaced by re-encoding only the ending. The rest was copied bit for bit.
- In ZERO, ONE four riding shots were redrawn, taken again and spliced in by frame number: frames 815 to 839, then 1840 to 1861, 1922 to 1940 and 3293 to 3336. Every frame outside the re-encoded stretches stayed hash-identical, and the audio bit for bit.
- In [ADA LOVE](https://si01.agenc.ag/films/ada-love/) a frame comparison between two versions confirmed that only 140.62 to 152.00 seconds had changed.

The splice has four steps. Copy the stream up to the last keyframe before the change. Re-encode from there through the change to the next keyframe after it, with the same encoder settings. Join the parts. Lay the untouched audio back under them. Then prove it: hash every frame of the old file and the new one, and compare the lists outside the range.

```
ffmpeg -i film.mp4 -map 0:v -f framemd5 film.md5
```

A defect inside a take can sometimes be fixed without a new take. One take in THE GOOD EARTH was right except that her mouth had never been drawn. The lips were added to the still by an image edit, then to the take by a video edit: Seedance 2.5 Draft in edit mode, with the take as the video and the fixed still as the image. The prompt named the one area to change, between her nose and her chin, said what the new mouth does (closed, still, on every frame), and listed what must not be touched: her eyes, her cap, the chrome forearm that crosses her face, the camera and the order of events.

It came back with the same 145 frames and no shift. Count the frames of every edit: one in NOT ABOVE YOU returned 153 frames for 158, with the lips up to 4 frames late by the end.

## Delivery

One file: 1920 x 1080, 24 fps, H.264 High, yuv420p, tagged BT.709, AAC LC at 48 kHz, with the index at the front of the file so it plays at once. A source tagged BT.601 is converted as it is cut. Most of our films end on a studio ident of 4.5 seconds, 108 frames: ZERO, ONE is 3,810 frames of film and 108 of ident.

Check the written file, not the settings that made it.

```
ffprobe -v error -show_entries stream=codec_name,profile,width,height,r_frame_rate,pix_fmt,color_space,nb_frames,sample_rate -of default=nw=1 film.mp4
```

- The frame count is the song's length times 24, plus the end card.
- Frame 0 is neither black nor fading in.
- The sound starts with the picture and the song sits at lag 0 against the song file. Loudness is read and reported at this step, never changed.
- Frame 0 goes out beside the file as a PNG.

Graphics and sung words go on after the cut is locked: see [Post](post.md).
