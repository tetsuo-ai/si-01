# Finishing the film

From the picks to the delivered file, and the fixes after it: the cut, the words, the checks and how to read what they find, delivery with the person's own end card, the vertical, the teaser and the vertical teaser, the poster, the post text, and a fix. The whole run is in [film.md](film.md). The manual's pages behind this one: [The cut](manual/cut.md), [Post](manual/post.md) and [Checks before anything ships](manual/checks.md).

## The cut

```
si01.py cut --review
```

What it makes, frame for frame:

- Each shot gets exactly the frames between its start and its end on the song, counted at the film's frame rate, in order, so no frame is lost or doubled at a cut.
- A moving shot (kind `shot`, `sung` or `talk`) plays its take from frame `enter` on. A moving shot with no take yet holds its still, and a still shot holds its still.
- Every picture is scaled to fill the frame, cropped at its centre and turned into BT.709. A take's frame rate is brought to the film's first, so `enter` and every frame number count frames at the film's rate.
- A take that runs out before its shot ends holds its last frame, and the cut says for how long.
- The sound is `song/song.wav` for the whole length. A take's own sound is dropped, except in a shot set to `"keep_audio": true`, where it is laid over the song, placed to the sample, with a 15 ms fade in and out at both ends of what it lays.

It writes `cut/cut.mp4`; `cut/cut.json`, the shot list (each shot's file, enter, first frame and frame count) that delivery and fixes read; and with `--review`, `cut/review.mp4`, the same frames with the shot id, the time and the frame number at the top left. It counts the frames of the finished file, and when the count is wrong it fails and leaves the last good cut in place.

It refuses a board with overlapping shots, a pick that points at a missing file, an unknown kind, or a shot with no still and no take. For a shot with nothing picked yet, `si01.py cut --board` holds a card instead: the board cut shows each shot's still, else a frame of its take, else a card with its id, section, scene and sung line, in `cut/board.mp4` and `cut/board-review.mp4`. `si01.py board` lays the same board out as a page, `board.html`, and as pictures, `board/board-1.jpg` and on: every shot with its picture cropped the way the cut crops it, its times, kind, camera, words and scene, three frames of its take, and a mark on every pick that is missing or stale, with the reason (a take made from another still than the one picked now, a take too short from its `enter`, a take made for another kind of shot, an order whose prompt no longer holds the shot's scene or action, a pick made after the yes on the picks).

Read every note the cut prints, and act on it:

| The note | What to do |
|---|---|
| A shot has no take yet, so its still is held | Fine for a preview. Before the cut lock, every moving shot has its take. |
| A take runs out early, so its last frame is held | Lower its `enter`, shorten the shot, or make the take longer. |
| Frames between two shots have no shot, so they are black | Move a neighbour's start or end to close the gap. |
| A shot is a few frames long and reads as a flash | Keep it only if the flash is meant. |
| A shot that keeps its take's sound shows a still, or its take has no sound | Check `keep_audio` and the pick. |
| The take's sound laid over the song hits full scale | Listen there. Lower that take's sound or leave it out. |

### Where a take enters

`enter` in a shot of `film.json` is the number of the take's frames to skip; `si01.py shot s05 enter=3` sets it.

- **A Seedance 2.5 first-frame take**: 3. Its frame 0 is the still, and the picture springs in about 0.7 percent over frames 0 to 3.
- **A jolt in the first frames**: the take's check names the frame to start from ("enter 4" skips a jolt between frames 3 and 4).
- **An event on a beat**: step through the take and note the frame where the event happens. Set `enter` to that frame minus the number of frames from the shot's start to the hit, so the event lands on the hit. Leave 8 to 10 frames after the event before the cut.
- **A sung or talking take**: the slice's lead frames, which `pick` sets. When the take's sound lags, its check names the frame to set instead: the lead plus the lag.

After a change, `si01.py check takes/FILE --shot SHOT` again: it fails a take that is now too short for its shot from its `enter`.

A frame of a take can also become a still: `si01.py pick SHOT TAKE --frame N` counts frames the same way, at the film's fps from the take's first frame (-1 is the last), so `--frame 3` is the frame the cut shows first at `enter` 3. Add `--crop x,y,w,h` for part of that frame. The shot keeps what its still was cut from in `"source"`.

### Boundaries, slivers and the shot list

- Shot boundaries sit on bar lines or on the start of a sung line: `song/map.json` holds the `downbeats` and each line's `start`. `si01.py shot s04 end=26.04` moves one, and the next shot's start with it.
- A sung shot holds to the end of its phrase. A cut in the middle of a held note reads as a mistake.
- A sliver is 1 to 5 frames of a shot between two cuts, and it reads as a flicker. Before the cut lock, read `cut/cut.json` and list every shot under 0.6 seconds; keep only the flashes that were meant.

### The review and the yes

Show `cut/review.mp4`. Notes come by shot number, and only the shots named change: a new pick, a new `enter`, a new take, a boundary moved. Cut again and show it again. When every still and take in it is approved, `si01.py lock picks`; when the cut is approved, `si01.py lock cut`. A pick made after the cut makes `si01.py where` show the cut as older than a pick: cut again. A fix is the one exception (below): the master holds it already.

## Words

```
si01.py words
```

It reads `song/map.json` and `cut/cut.mp4` and writes three files:

- `cut/words.mp4`: the cut with the sung words drawn in: the same frames, the same length, the cut's own sound.
- `cut/words.json`: every word with its time and the first frame it is drawn on, and every row with the frames it is up.
- `cut/words.ass`: the same words as an ASS subtitle file, for an editor or a player.

The styles (`--style NAME`; the choice is kept in `film.json` for later runs):

- `low`: low on the left, in short rows of a few words. Each word appears on its own start, and the row clears at the end of its line. The default.
- `center`: one large line in the middle. Each word appears on its own start.
- `karaoke`: the whole line, low in the middle, from its first word on. Each word lights up on its own start.

Every style is white type with a soft dark shadow, sized for a phone. No word is drawn before its start: a word's first frame is the first frame at or after its start time. Every word in the map is drawn exactly once, and the kit proves it by reading the words back out of the ASS file before it draws. The type is drawn by libass through ffmpeg in the kit's own fonts (Archivo, under the SIL Open Font License); an ffmpeg without libass gets the same layout drawn with drawtext. Homebrew's plain `ffmpeg` on a Mac has neither, so it cannot draw the words: `brew install ffmpeg-full` has both, and the kit finds it by itself, though it is keg-only and not on PATH. When the font lacks a letter, the line says so.

Show `cut/words.mp4` with the sound on, and let the person choose the style. A wrong word is fixed at its source: the lyric sheet or `song/words.txt`, then `si01.py map`, then `si01.py words` again. Words are never painted onto the picture by hand.

The words are the one graphic layer the kit draws. Anything more follows [Post](manual/post.md): nothing on a face, every number on screen measured or checked, colours and type taken from the film, every frame read at phone width.

## The checks

```
si01.py check FILE
```

It checks a still, a take, a sung or talking take, a cut, a delivery file or a sound, and says what is wrong in plain words. The kind comes from `--kind` when given, else from where the file sits: `out/` holds delivery files, `cut/` holds cuts, `takes/` and `drop/` hold takes. A sheet is a picture, so `--kind sheet` checks it as a still. A take's shot comes from `--shot`, else from the shot that picked it, else from the order id or a shot id in its name.

Every finding has a level:

- **fail**: it will look or sound wrong in the film. The command ends with exit code 1.
- **warn**: it needs a look.
- **info**: a measured fact.

Flashes and jolts are reported as information and never fail. The checks report; they never limit a creative choice.

### A still

It measures the file: black, blank or one flat colour; a file so small it is a placeholder or a broken download; a see-through layer, which can show as black; its shape against the film's frame, and the share of the picture that filling the frame would crop away; how far the cut must scale it up. Sheets and delivery pictures are not compared with the frame.

What it cannot see is her: it reads the file, not the picture. Open every still at full size and go through the list in [Checks before anything ships](manual/checks.md): each person whole at thumbnail size; every limb traced; every hand named, with its palm and thumb; every face; the pose in one line; her sword, one, end to end on one line; her regulation, with the cap on, the eyes not glowing, the patches upright. Automatic checks that count fingers have passed hands with the thumb on the wrong side, so name each hand yourself. Check again after every edit, because an edit redraws the whole picture.

### A take

It measures: the frame rate, frame count, length and size; whether the take is long enough for its shot from its `enter`; freezes (one picture held for 0.15 s or more inside the part the cut uses is a warning, 0.5 s or more a fail); choppy motion (the picture changes too few times a second against the film's rate); black frames; a jolt in the first frames, with the frame to start from; and whether it has its own sound.

It writes a take strip, `takes/NAME-strip.jpg` (beside the take when no film holds it): the take at 0, 25, 50 and 75 percent of its frames and at its last frame, each tile labelled with its time and frame number and marked when the cut does not use it, with a cell of the take's facts. Look at her in every tile: the same face, hair and uniform from first to last, her cap on, her sword where her file puts it.

Then by eye: play it at full speed more than once; frame 0 against its still; the edges; her, to the last frame; no cut inside the take; the last frame at full size. A take on threes once walked past the held-frame measure, so step through one second of every take. Winks and smirks are judged on crops of both eyes, by eye.

### A sung or talking take

```
si01.py check takes/sg-s07-01-1.mp4 --shot s07
```

On top of the take's checks:

- **The lag.** Its own sound lined up with the shot's slice (`song/slices/s07.wav`), in milliseconds and frames. Within half a frame is in step; more than one frame is a warning, and the line says how far to move the picture.
- **The match**, from 0 to 1. Under 0.6 the take's sound is not the slice: the model made its own sound or carries other audio. Reject it, or judge it by the strip alone.
- **Two lags that fit about equally**, where the sound repeats in step: the one nearer zero is taken, so check the strip before you trust it.
- **The mouth strip**, `takes/s07-mouth.jpg`: one tile at the start of each sung word in the shot, labelled with its song time. Lips open on every word and closed in the gaps. When the map has no words in the shot, the tiles sit at each start of sound. The take strip is drawn as for any take.
- **Where the shot's start falls in the take**, as a frame. When the cut enters the take anywhere else, the line says by how many frames her mouth would run late or early, and the `enter` that sets it right.
- A slice that does not exist yet is a warning: cut it with `si01.py slice s07`.

A take from H3 Max Lip Sync always matches, because it plays back the audio it was sent: its strip and your eye are the check. Look at every other face in a sung take too: a second figure once sang along.

### A cut

It measures the frame rate and size against the film; the frame count against the shots (one frame off is a warning, more is a fail); the sound against the song at three places, as an offset, a drift between them, or no match at all; black stretches, named by shot; freezes inside moving shots (not counted as faults in a board cut); and flashes, listed as information.

### A delivery file

It reads the file as written: H.264 High, 4:2:0 at 8 bits (`yuv420p`), colour tagged BT.709 in limited range, AAC LC at 48 kHz, an MP4 with its index at the front, no leftover tags, chapters, XMP or extra tracks. For leftovers it prints an ffmpeg line that strips them without a new encode.

### A sound

The length, the sample rate, the channels and the peak; silence; a sound that reaches full scale; and, for a voice line or an effect, one that is still sounding in its last 50 ms, where the last word or sound may be cut off.

### Two more looks before delivery

Frame 0 is the thumbnail: a complete picture, at full opacity, with no fade in. Pull it out and look at it alone:

```
ffmpeg -i out/master.mp4 -frames:v 1 out/frame0.png
```

Read a frame at phone width: scale it to 390 pixels wide and read the words.

```
ffmpeg -ss 30 -i out/master.mp4 -frames:v 1 -vf scale=390:-2 cut/phone.png
```

Then watch the whole film once, start to end, with the sound on.

## Delivery

```
si01.py deliver --card FILE --vertical --teaser 60-90 --poster auto
```

This one command makes the master, the vertical, the teaser and the vertical teaser, and the poster.

**The master**, `out/master.mp4`, is made from the cut with its words (`cut/words.mp4`), or from the plain cut when no words are drawn: H.264 High at 4:2:0, tagged BT.709 in limited range, AAC at 48 kHz, its index at the front, and no tags at all. Every shot starts on a keyframe, so a later fix can replace one shot and copy every other frame. Its sound is the cut's, with the sound effect cues of `film.json` laid over it ([sound.md](sound.md)). When nothing it is made from has changed (the cut with its words, the end card and the cues), `deliver` keeps the master it made before, with any fixes in it. What was delivered is recorded in `out/deliver.json`.

It refuses, and says why, when the words were drawn on an older cut, when the cut's frame rate or size differs from the film's, when a master made again would lose a fix, when the end card it remembers is gone, and when a cue in `film.json` has an `"at"` that is not a number of seconds from 0 up, a `"gain"` that is not a number, or a file that is gone or holds no sound.

**The end card** is the person's own: their name or their studio's, as a picture held 4 seconds or a short video with its own sound, fitted whole into the frame on black. No credit to us is required, though a mention of AgenC or TetsuoAI is appreciated; whether to add one is the person's choice. `--card FILE` sets it, a later `deliver` keeps it, and `--card none` drops it. Our films end on our studio's ident; theirs ends on their own card ([Using SI-01](using.md)).

A person with no card of their own gets one from their words. `--card-text TEXT` makes the end card in both shapes: `out/card.png` at the film's frame and `out/card-vertical.png` at 1080 x 1920, on her site's navy in the kit's Archivo, the first line large in bone white and any further lines (a new line, or `\n`, starts one) smaller under a short brass rule, every row centred and long lines wrapped evenly. It holds up to 6 lines and 240 characters, so it reads in its 4 seconds. The same words give the same picture, so the master is kept. Give the card one way, `--card FILE` or `--card-text TEXT`, not both:

```
si01.py deliver --card-text "Made by Maya\nThanks for watching" --vertical
```

`--card-vertical FILE` gives the vertical its own version of the end card, and makes the vertical: held as long as the master's card, with the master card's sound under it. It is remembered for the card it was given with, and `--card-vertical none` drops it. Without one, the vertical fits the master's card whole, or uses the tall card `--card-text` made.

**The vertical**, `--vertical`, makes `out/vertical.mp4` at 1080 x 1920. Each shot is cropped across the frame at its `vx` in `film.json`, which places the 9:16 band across the width it can move in: 0 puts the band against the left edge, 1 against the right edge, 0.5 in the middle, and a shot with no `vx` is centred. `vx` is not the band's middle: on a 1920 x 1080 frame the band is 608 pixels wide, so its middle moves from about 16 to 84 percent of the width, and a band centred on a point x pixels across takes `vx` = (x - 304) / 1312. `si01.py shot s06 vx=0.3` sets it and says where the band then sits, in pixels and as its middle's share of the width. The sung words are laid out again low in the tall frame: in the low and karaoke styles two rows fill about 84 to 90 percent of its height, since at 70 to 76 percent they crossed her mouth in a close shot. The end card is fitted whole. Its picture comes from the plain cut with every fix put back in, so no word is cut in half by the crop. Check every shot's crop: her face and her cap inside the frame, and no word across her face. Sheets of frames, one frame every 2 seconds and twelve to a sheet, show them at a glance:

```
ffmpeg -i out/vertical.mp4 -vf "fps=1/2,scale=216:-2,tile=6x2" cut/vertical-sheet-%02d.jpg
```

Set each shot's `vx` on what the shot is about (her face when she sings or speaks) and deliver again. The band holds still for the whole shot, so play the vertical at full speed: a subject that moves can leave it. Its frame 0 is the band of the first shot, so set that shot's `vx` on the hook. In the studio, a shot's dialog draws the band over the shot's picture as its `vx` slider moves. The manual's page: [Verticals and teasers](manual/vertical.md).

**The teaser**, `--teaser A-B`, makes `out/teaser.mp4` from the master between A and B seconds (`60-90`, or `1:00-1:30`), with a 0.25-second sound fade in and a 0.5-second fade out. Start it where a section of the song starts, on the first frame of a shot that works alone, and end it where a section ends: the sections are in `song/map.json` when the lyric sheet has section tags ([sound.md](sound.md)). With no sections, choose the stretch on the bars (`downbeats`) and the lines' start and end times in `song/map.json`, so it neither starts nor ends inside a sung word. Frame A is the teaser's first frame and its thumbnail.

`--teaser auto` picks the 10 to 15 seconds itself, around the hook: the line sung most often (at its loudest time in the vocal stem, else in the master's sound), else the loudest sung line. It never starts on a row of words that is fading out, nor inside a sung word except where a new page of words shows with a line's first word (a cut on the line, with a 20 ms sound fade), and it never ends inside a word. Of the starts and ends allowed, it likes no words on screen at the start, a cut between shots or a bar's first beat, the hook about a second in, and an end just after a line; each sound fade is shortened where it would dim a sung word. Its line says where it starts and ends and why. Watch it from its first frame: in a song sung with no gap near the hook, it starts on the frame a new line's words appear, which cuts up to one frame of that line's first word behind the 20 ms fade.

**The vertical teaser.** With `--vertical` and `--teaser` together (`A-B` or `auto`), deliver also makes `out/teaser-vertical.mp4`: the same teaser in the tall shape, the vertical's frames over the teaser's own span, with the teaser's sound fades, at 1080 x 1920. It is the short to post on Shorts, Reels and TikTok, and the delivery check runs on it too.

**The poster**, `--poster SECONDS` or `--poster auto`, makes `out/poster.jpg`, 1920 x 1080 (the film's frame scaled to cover it), with no words on screen: at a second where the master shows words, the same frame is taken from the plain cut, or from a fixed shot's file. `auto` weighs one frame per shot, from the longest run with no words on screen, for detail, contrast, colour and a good light, puts the shots she is in first (the shots whose `cast` names `si01`), and names the next best ones. When words are on screen all through every shot of hers, her frame is taken from the plain cut without them. It does not judge her face: look at the poster, and choose another second with `--poster SECONDS` when another frame is the film's picture. In the studio, Watch shows the next best frames, each with a button that makes it the poster.

**The post text**, `out/post.txt`, is a draft for the people who watch, which the person edits: the title, the first line of the story, and what in the video was generated and with which tools ("The pictures in this video were generated with GPT Image 2.6, and the moving shots with Seedance 2.5."). It names only what the cut and the master use, each file traced to the order that made it. Where files were picked from outside the kit's orders, it says "some of" them, or leaves a bracket for the tool when none can be traced, and `deliver`'s line names those shots. `deliver` writes it again only while nobody has edited it. Its last line names the AI agent the film was built with and links the kit's page, so the next person can make one too. Claude Code is found by itself; another agent names itself once with `have --agent NAME`. It is a request, not a rule: the person keeps the line or deletes it. What we ask of anyone who posts work with her ([Using SI-01](using.md)): say what is generated, release it under their own name, and never present it as a film or a song of ours. Keep her on model, in character and dressed, with no living person beside her.

Then `deliver` runs the delivery check on every file it made and lists what it found. It also reads the loudness of the master and the teaser (ffmpeg's ebur128: the integrated loudness in LUFS and the true peak in dBTP), prints it and records it in out/deliver.json; it never changes the level. When the master is made again, it says which of `out/vertical.mp4`, `out/teaser.mp4`, `out/teaser-vertical.mp4` and `out/poster.jpg` are left from the earlier master, and the options that make them again.

Show the person frame 0, the master, the vertical, the teaser, the vertical teaser, the poster and the post text, and hand over each file by its full path. In the studio, Watch plays the master, the vertical and the teaser, and shows the poster and the end cards; the vertical teaser is in `out/` beside them. Sound effects, where the film has them, are laid by deliver from the cues in film.json ([sound.md](sound.md)).

## A fix after delivery

```
si01.py fix s12 takes/tk-s12-02-1.mp4
```

It replaces one shot's frames in `out/master.mp4` with a new take or still, and proves every other frame unchanged:

1. It finds the shot's frames from `cut/cut.json`, checked against what `deliver` recorded.
2. It encodes again only the frames from the keyframe at or before the shot's first frame to the keyframe at or after its end, which in a master made by `deliver` is the shot itself, with the master's own x264 settings read back from its stream. A take enters `enter` frames in, as in the cut. When the master carries words, they are drawn on the new frames.
3. It copies every other packet as it is, the sound too.
4. The proof: both files are decoded and every frame hashed. Every frame outside the range must hash the same as before, the sound packets must be the same, and the H.264 parameter sets must match byte for byte. Only then does the new master take its place.
5. The old master is kept as `out/master-before-s12.mp4`. When the new file fits the shot's kind (a take for a moving shot, a still for a still shot), it becomes the shot's pick, so a new cut keeps the fix; otherwise the line says what to change. A fixed still drops the `"source"` that said how the old still was cut.

Fix only the shots the person flagged. The fix's line names every delivered file that still shows the old shot, and ends with the `si01.py deliver` that makes them again from the fixed master, each asked for the way it was first made: the vertical; the teaser and the vertical teaser when their frames meet the fix (a `--teaser auto` teaser is named auto again, so it keeps its frames and its sound fades); and the poster when it was taken from those frames (`--poster auto`, or its second). A poster taken from elsewhere in the film is left as it is. After `si01.py fix`, `where` asks only for the yes on the picks, shown on `out/master.mp4`: the master already holds the fix, so the cut, its yes and the words are not asked for again. A later `cut`, `words` and `deliver` carry the fix, and `deliver` refuses to make a master again that would lose one.

When `fix` refuses, it says why and changes nothing: the master changed since `deliver` made it, or the cut changed after the master was made (deliver again first), or no x264 setting on this computer gives the master's exact parameter sets (deliver again, then fix). A shot that keeps its take's sound keeps the old take's sound in the master: make the cut and the master again to change it.
