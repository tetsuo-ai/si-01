# Sound effects and the mix

Lay sound effects under a song that never moves: sounds the picture makes, each one measured before it is placed, nothing for the graphics, no ducking, and the loudness read and written down, never changed.

## The short version

- The song is the clock. Effects go under it, and nothing moves it.
- Give sound to what the picture does: engines, wind, steps. Graphics stay silent.
- Keep harsh words out of a sound prompt. The model makes exactly the sound you name.
- Measure an effect before you place it. A held tone above 4 kHz hurts at any level.
- Never duck the music under a voice. Give it one level and leave it there.
- Read the loudness of the finished file and write it down. Do not change it.

## Three films with effects under the song

| Film | The effects | How they sit |
|---|---|---|
| [WANTED](https://si01.agenc.ag/films/wanted/) | 106, generated with ElevenLabs | Each was checked for stray music and voices, placed on its frame and panned to its source. |
| [Absolutely Right](https://si01.agenc.ag/films/absolutely-right/) | 55, generated with ElevenLabs SFX v2 | Under the untouched song. |
| [NOT ABOVE YOU](https://si01.agenc.ag/films/not-above-you/) | Generated with ElevenLabs Sound Effects v2 | Under the remastered song. A layer of interface click sounds was taken out. |

None of the three moves the song: see [The cut](cut.md).

## What gets a sound

The sound layer is what the picture makes: an engine, the wind, steps. A graphic makes no sound. The third version of NOT ABOVE YOU had a layer of interface clicks under its graphics, and it came out of the film.

Generated weapon sounds did not hold up under the song of one of our films: its blasts and gunshots were taken out, and its sword strokes, footsteps and the roar of a falling wreck stayed. Before a blast or a gunshot goes through a whole film, play a ten-second test of it against the song.

A take's own sound is not an effect until you have heard it alone. Most of the generated takes of WANTED carried generated music. In a kit film a take's sound is dropped, and it goes into the cut only when its shot has `keep_audio` in film.json: the cut then lays it over the song in that shot's range, to the sample, with a 15 ms fade at both ends.

## Write the effect, then measure it

Name what makes the sound, what it hits or moves through, how near it is, and the space it is in. End the prompt with "No music and no voices."

Leave out screech, shriek, squeal, whine and scrape unless that is the sound you want. On one of our films an effect prompted as "screeching torn metal" went into the first 70 seconds four times. A third of its energy was a pure tone near 5.5 kHz.

The commands on this page are [the kit's](https://si01.agenc.ag/kit/) script, run from inside your film folder: `si01.py` stands for `python3` and [the script's full path](https://si01.agenc.ag/kit/#from-a-terminal). This one writes the request for ElevenLabs Sound Effects, with the checks for the result:

```
si01.py build sfx --set sound="A heavy steel door slams shut in a long concrete corridor, close to us, with a short echo."
```

`si01.py order sfx` writes the effect orders in the form of the routed sound tool. A check of an effect reports its length, sample rate, channels and peak, fails a silent file, and warns when it reaches full scale or is still sounding in its last 50 ms:

```
si01.py check sfx/FILE.wav
```

Then look at it. A held tone draws a straight horizontal line across a spectrum picture:

```
ffmpeg -i fx.wav -lavfi showspectrumpic=s=1024x512 fx.png
```

A held line above 4 kHz is low-passed or the effect is made again. On the screeching effect an eighth-order low-pass at 1.7 kHz kept the punch, and the level in the band of the tone fell from 0.8 dB to -66 dB. Four two-pole low-pass filters in a row make an eighth-order one:

```
ffmpeg -i fx.wav -af "lowpass=f=1700,lowpass=f=1700,lowpass=f=1700,lowpass=f=1700" fx-low.wav
```

- **One hit, one place.** That screech was one file used four times. A designed hit is not used again within a minute.
- **Near-silent beds.** Effect beds that came back near silent and were raised by 20 to 30 dB brought their noise up with them.
- **Music and voices.** Check every effect for both, as WANTED did for all 106.

## Place it on the song's clock

Lay each effect on the frame of what makes it, and pan it toward where that is in the picture, as WANTED did. Trim the silence at its head first, so the sound starts with the picture. Fade every piece you place over 15 ms at both ends: a hard edge on a sample that is not silent is a click.

The kit's cut carries the song, plus the own sound of any take whose shot has `keep_audio`. Its deliver lays the effects: list each one in film.json as a cue with `"at"`, the second of the song where it starts, and a `"gain"` in dB if it should be quieter or louder, then pick its file with `si01.py pick CUE FILE`. Deliver adds every such cue over the song to the sample, from the file's first sample, faded in and out over 15 ms, and never moves the song or changes its level. It does not pan: a mono effect plays on both sides at its own level. An effect panned toward its source is laid in an editor over the delivered master, and the song stays where it is. Check the file you export:

```
si01.py check film.mp4 --kind deliver
```

After the mix, listen through the whole film for a held high whine, and draw the spectrum of any stretch you doubt. The tones we have had to take out sat between 4.5 and 7 kHz and held for a quarter of a second or more.

```
ffmpeg -ss 50 -t 20 -i film.mp4 -lavfi showspectrumpic=s=1024x512 stretch.png
```

## One level for the music

Never lower the music under a voice and raise it again after. A level that moves draws attention to itself. One flat level reads as meant.

- Measure the music's integrated loudness, work out one offset in dB, and apply it as one volume change.
- A one-pass loudness normaliser on the music counts as ducking, because it moves the level as it goes.
- Prove the level is flat. Render the mix with the voice muted and compare the music's envelope with the untouched source. A flat gain leaves a gap between the two with a standard deviation under 0.25 dB and a correlation above 0.99.
- On one narrated film of ours the voice sat about 16 dB over the music, and a transcriber read every word.
- When a line is lost under loud music, lift the voice and leave the music alone. On one film we added the film's own vocal stem back in the line's window, 6 dB up with 0.15 second ramps, and checked the line with a transcriber.

In a music video the song is the mix. It is never ducked and never re-levelled.

## Read the loudness and write it down

Loudness is read at delivery and written down with the film. It is never changed on the way out. The kit's deliver carries the cut's sound into the master without changing its level, reads the loudness of the master and the teaser with ffmpeg's ebur128 filter, and writes it into out/deliver.json. The same reading by hand:

```
ffmpeg -nostats -i out/master.mp4 -af ebur128=peak=true -f null -
```

The summary at the end gives the integrated loudness (I, in LUFS) and the true peak. WANTED, with its 106 effects under the song, measures -12.03 LUFS and -1.66 dBTP.

How the sound is cut in a talking shot is on [A talking shot](talking.md).
