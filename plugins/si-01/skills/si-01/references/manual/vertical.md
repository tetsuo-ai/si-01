# Verticals and teasers

Cut a 9:16 vertical and a teaser from the delivered master: place the crop shot by shot, keep the hook in the first frame, start on the song's own shape, and never build the film again for a short.

## The short version

- Make the vertical and the teaser from the delivered master. Never build the whole film again for a short.
- A 9:16 band cut from a 16:9 frame keeps under a third of its width. Place it shot by shot.
- Frame 0 is the thumbnail of every file you post: complete, at full opacity, with the hook inside the frame.
- Lay the words out again for the tall frame. Never crop the wide frame's words.
- Start a teaser on a cut, at the start of a section of the song, and end it at the end of one.
- Pull frame 0 of every file you post and look at it alone.

## From the master, never from scratch

The teaser of [ATTENTION IS ALL YOU NEED](https://si01.agenc.ag/films/attention-is-all-you-need/) was 23 seconds of its first five shots. It was built from the film's own picture for those frames, with three takes finished at 1080p for it, and the graphics were drawn over that range only. The first plan was to rebuild the whole film for it, about 25 minutes of work. The short way took about 5.

The commands on this page are [the kit's](https://si01.agenc.ag/kit/) script, run from inside your film folder: `si01.py` stands for `python3` and [the script's full path](https://si01.agenc.ag/kit/#from-a-terminal). The shorts are made by `si01.py deliver` from the delivered film, and a deliver with nothing changed reuses the master, fixes included.

```
si01.py deliver --vertical
```

This makes `out/vertical.mp4` at 1080x1920, with as many frames as the master. Each shot is cropped at its own place, the sung words are laid out again low in the tall frame (two rows of the low style fill about 84 to 90 percent of its height), and your end card is fitted whole. Its picture comes from the plain cut with every fix put back in, so no word of the master is cut in half by the crop. When the cut has changed since the master was made, the vertical is cropped from the master itself and shows only the words inside its band.

A wide end card fitted into a tall frame leaves it small. `--card-vertical FILE` gives the vertical its own version of your card, held as long as the master's. With no card of your own, `--card-text "Made by NAME"` sets your words on a plain card in both shapes, so each file ends on a card made for its frame.

```
si01.py deliver --teaser 60-90
```

This makes `out/teaser.mp4` from the master between 60 and 90 seconds; `1:00-1:30` works too. The picture is cut on whole frames as it is in the master. The sound fades in over 0.25 seconds and out over 0.5. Each file is checked as it is written, and the delivery check runs on every one.

`--teaser auto` finds the stretch itself: 10 to 15 seconds around the hook, the line sung most often, else the loudest sung line. It starts inside a sung word only where a new line begins, never on a row of words fading out, and never ends inside a word; it prefers a start on a cut or a bar's first beat and an end just after a line. Its line says where it starts and why. Watch it before you post, as you would any start you chose.

```
si01.py deliver --vertical --teaser auto
```

Asked for together, the vertical and a teaser also make `out/teaser-vertical.mp4`: the same teaser in the tall frame, the vertical's frames over the teaser's own span with its sound fades. It is the shape most feeds take for a short, and the delivery check runs on it too.

`--poster auto` makes `out/poster.jpg`, 1920x1080, from the frame with the most detail, contrast and colour among frames with no words on screen, the shots she is in first, and names the next best ones. When words are on screen all through her shots, her frame is taken from the plain cut without them. It does not judge her face, so look at it, and give `--poster SECONDS` for the frame you want.

## Place the crop shot by shot

The kit cuts a band 608 pixels wide out of a 1920x1080 frame, under a third of the picture, and scales it to 1080x1920. Each shot slides the band by its `vx` in film.json: 0 puts it at the left edge, 0.5 in the centre, 1 at the right edge. A shot with no `vx` is centred, and the deliver line says how many shots a `vx` placed. `si01.py shot s06 vx=0.3` sets a shot's `vx` and says where its band then sits across the frame.

Our frames were composed for 16:9, and they put the subject off centre:

- The opening still of [WHAT YOU BRING](https://si01.agenc.ag/films/what-you-bring/) fills the right two thirds of the frame with her face and leaves the left third open for type.
- The still behind frame 0 of [NOT ABOVE YOU](https://si01.agenc.ag/films/not-above-you/) puts her head and shoulders in the right half and brings the crown in from the bottom edge, in two gloved hands.
- The first verse sung frame of [hello, world](https://si01.agenc.ag/films/hello-world/) puts her face on the left third.

Set each shot's `vx` on what the shot is about: her face when she sings or speaks, the crown when the shot is the crown. The band holds still for the whole shot, so play the vertical at full speed: a subject that moves can leave it.

## The hook in the first frame

Frame 0 is what a feed shows before anyone presses play, and the hook has to land inside a second. It is complete, at full opacity, with no fade from black and no bare title. Frame 0 of each of these was built as one picture:

- **[ZERO, ONE](https://si01.agenc.ag/films/zero-one/).** A thumb rocks the switch that turns her off. On the song's first four hits she goes dark and comes back, so the story's rule is on screen inside two seconds.
- **[Absolutely Right](https://si01.agenc.ag/films/absolutely-right/).** The whole joke as one picture: she on a tower ledge, a man hanging from a clock stopped at three, his chat bubble in the sky.
- **NOT ABOVE YOU.** A crown is held out to her, and her eyes are on the lens over it.

In the vertical, frame 0 is the band of the first shot, so set that shot's `vx` on the hook. A teaser's frame 0 is the master's frame at its start, so start it on the first frame of a shot that works alone. Pull frame 0 of every file and judge it as a still:

```
ffmpeg -i out/vertical.mp4 -frames:v 1 vertical-frame0.png
```

Then read it at phone width, as [Post](post.md) describes: 390 pixels wide.

## A teaser on the song's own shape

A teaser is one stretch of the finished film. Start it where a section of the song starts, on a cut, and end it where a section ends, so the music never jumps in or out in the middle of a beat. The sections are in `song/map.json`, written by `si01.py map` from the lyric sheet's section tags or Suno's section map. A sheet with no tags gives a map with no sections: then start and end on the bars and the line times in the same file, never inside a sung word. The kit's short sound fades soften the two edges and change nothing between them.

## A shorter cut that skips part of the song

The kit's teaser, chosen by hand or with `auto`, is one stretch. A cut that leaves part of the song out is joined by hand. One of ours, 78 seconds for a social post, kept the opening and its hook, the first verse and chorus, and the outro, and was joined this way:

- **Whole sections, in song order.** Counters and callbacks then still run forward.
- **Joins at section boundaries only.** A verse's lines run back to back, so never join inside one.
- **One shift per piece.** Picture and sound move by the same whole number of frames, so lip sync stays exact.
- **No slivers.** Where a join would leave 1 to 5 frames of the wrong shot, hold the last frame of the outgoing shot instead.
- **The song's own stops.** Measure the level at every join. That cut's first chorus ended on a stop near -35 dB, and the next section came in on its downbeat, a stop into a drop. Never jump into full music in the middle of a beat.
- **Pickups and breaths.** A pickup word before the downbeat comes from the vocal stem alone, laid over the stop. Listen for the next line's breath before a cut point: one started 45 ms before its bar.

Then check every frame against its frame in the film, the sound at lag 0 in every piece, the peak no higher than the film's, frame 0, and each join for a click.

## Before you post

Check every file you post, and again after any change:

```
si01.py check out/vertical.mp4
```

The deliver also writes `out/post.txt`: a draft for the people who watch, with the title, the first line of the story, and what in the video was generated and with which tools, ending on a line that names the AI you built it with and links the kit. Edit it before you post. The delivery format itself is on [Checks before anything ships](checks.md).
