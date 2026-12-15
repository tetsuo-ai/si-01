# Sound

The song is the film's clock. Every shot, every sung word and every effect is placed in seconds of the song, and the song itself is never moved. This guide covers the song (theirs, or one made for the film), the lyric sheet, the song map and how to check it by listening and by eye, the stems and the slices that sung shots are made from, voices, sound effects, and the mix rules from our films. The whole run is in [film.md](film.md). The manual's page on songs: [Writing the song](manual/song.md).

## The song

### A song the person brings

- It must be a song they may use. The songs in our films are not for other films: write your own, and never re-release ours or their stems ([Using SI-01](using.md)).
- Songs made on Suno's Free and Basic plans are personal and non-commercial. Pro and Premier songs may be used commercially after a permitted download. Every model has its own terms for what may be done with its output.
- Any audio file ffmpeg reads will do. `si01.py start` decodes it once into `song/song.wav`, 48 kHz stereo, and everything after is timed on that file.

### A song made for the film

Write it before you make it (the manual's song page has the method and our examples):

- Three or four hooks first, each with a premise of one line: who sings, what they want, the turn. Each premise a different idea. Write the song on the one the person picks.
- A story with people in it: named people, a want, a turn and a cost.
- Whole sentences in plain words, each line one picture. Numbers written as words, and real numbers exact.
- The style prompt opens with the genre, then the tempo and key, the voice and the sounds, and ends on the mix. On Suno v6 the first style words weigh most and artist names are blocked: describe the sound. Unwanted sounds go in the exclude list. Section cues go in the lyric as tags in square brackets. Variety 0 keeps the tags.

The builder writes both parts in Suno's form:

```
si01.py build song --model suno-style --set genre="melodic drum and bass, 160 BPM, A-flat minor" --set voice="warm female alto" --set sounds="rolling breakbeats, deep sub bass, soaring synth leads, wide festival mix" --set exclude="choir" --set verse="..." --set hook="..."
```

```
si01.py build song --model lyric-layout --set genre=x --set voice=x --set sounds=x --set verse="first line / second line" --set hook="first line / second line"
```

The lyric form keeps each box on one line: put each sung line on its own line where a slash is typed. Suno takes up to 5,000 characters of lyric and 1,000 of style.

Where to make it:

- **Suno, through its connector.** The agent calls Suno's own MCP server with the person's Suno sign-in (in beta). It asks for 15 to 360 seconds and makes two songs a call. Wait for them to finish, then download the picked one as WAV; when a download would use one of the person's Suno downloads, ask them first. The same sign-in gives free word alignment and a beat and section map for Suno songs, and stems on Pro and Premier: save them for the song map (below).
- **Suno, in its app.** Paste the style, the exclude list and the lyric yourself. Suno's terms bar robots, so no browser agent drives it.
- **ElevenLabs Music**, with an ElevenLabs key. Send the model id `music_v2_5`: the API's default is still `music_v1`, which goes on 2027-01-31. It runs from 3 seconds to 5 minutes, gives word times when asked, follows an arrangement (in our tests it sang all 43 test words, and a 276-second song came back in 26 seconds), and refuses the lyrics of existing songs.
- **Lyria 3.5**, with a Gemini key: a full song with your lyric, and no word times, so the words are mapped afterwards. The kit cannot send it yet; a song made with it elsewhere starts a film like any other song (`si01.py start "TITLE" --song FILE`).

The person picks the take by listening. Then measure it: the tempo you ask for and the tempo you get differ.

| Film | Tempo asked | Tempo measured |
|---|---|---|
| hello, world | 160 BPM | 162.70 BPM |
| ATTENTION IS ALL YOU NEED | 138 BPM | 131.63 BPM |
| WILL I BE OKAY | 170 BPM | 133.996 BPM |

A film starts from a song file, so start it from the picked take. Inside a film, `si01.py order song` writes the song as an order like any other, from the lyric sheet and the style in `film.json`: `"song": {..., "style": {"genre": "...", "voice": "...", "sounds": "...", "exclude": "..."}}`, or one line of style words. Its results land in `song/made/`. A film keeps the song it was started from: a new song means a new film folder started from the new file. A new song also moves every line, so every sung shot is made again on the new vocal.

## The lyric sheet

`song/lyrics.txt` is the lyric as sung:

- One sung line per line, and every repeat written out as many times as it is sung.
- Section tags on lines of their own: `[Verse 1]`, `[Chorus: drop]`, or `Chorus:`. They name the map's sections. A sheet with no tags gives a map with no sections, unless Suno's section map or a file of your own brings them, and the map's line then names none.
- Words in square brackets inside a sung line are left out of the map.
- Any editor's file will do: `si01.py start` saves the sheet as UTF-8 whatever it was saved as (UTF-16 from Windows PowerShell, Windows-1252 from Word's plain text), and says when it read it as Windows-1252, so its accents and quotes can be checked.

The map matches the words it hears to the sheet in order, so the map carries the sheet's own spelling. A sheet word that got no time of its own is placed between its neighbours and marked. When Suno's files carry the lyric and there is no sheet yet, `si01.py map` saves Suno's lyric as the sheet: check that it reads as sung.

## The song map

```
si01.py map
```

It writes `song/map.json`, with the tempo, every beat, the bars, the sections, the sung lines and the start and end of every sung word, and `song/words.txt`, every sung word with its time, for the person to check by listening. Every time is in seconds of `song/song.wav`.

| `--from` | What it reads | What it gives | Billed |
|---|---|---|---|
| `suno` | Files saved from Suno's connector in `song/suno/`, or `--dir DIR`: the lyric alignment and the beat and section map as `.json` files, and stems as audio files named for their part (vocals, instrumental, drums...) | Words, beats, bars, sections, the key; the stems decoded into `song/stems/` | No: alignment and analysis are free on Suno |
| `elevenlabs` | The lyric sheet, aligned against the vocal stem when there is one, else the song | Words | Yes, by the second of audio. It refuses while the film is held |
| `whisper` | The song or its vocal stem, heard by faster-whisper on this computer, when it is installed | Words, matched to the sheet | No |
| `grid` | `--bpm N`, and `--offset S` for the first beat | A steady beat grid | No |
| `manual` | `--file FILE`: a map, a word list such as `song/words.txt`, an LRC, SRT or VTT file, or JSON from any aligner | What the file holds | No |

With no `--from`, the kit takes, in this order: a `song/words.txt` changed by hand since the last map; Suno's files in `song/suno/`; a tempo given with `--bpm`; the words of the last map; faster-whisper when it is installed (with no sheet it hears the words and writes `song/lyrics.txt` from them, leaving out what it heard where the vocal stem is silent); else the beat alone, with the lyric sheet's words put in as guesses (below). It never picks a billed source by itself. A part one source does not give is kept from the last map of the same song, or filled in: beats estimated from the song, sections from the sheet's tags. faster-whisper and ElevenLabs alignment both listen to the vocal stem when there is one, else to the song. A plain `si01.py map` after a new stem keeps the words of the last map, so to hear them again on the vocal alone, run `si01.py map --from whisper`: `si01.py stems` gives that command when the last map's words came from faster-whisper.

- Suno's alignment works only for Suno songs, and marks the words it guessed. We have not measured it.
- ElevenLabs' alignment docs do not mention singing. On 30 seconds of a sung vocal stem with its 100 sheet words, it timed all 100, their starts a median 72 ms from our song map's (90th percentile 178 ms), mostly later.
- faster-whisper installs with `python3 -m pip install faster-whisper` (`py -m pip` on Windows; no PyTorch) and downloads its model from Hugging Face on its first run, which the map's line says (and, in a terminal, says before it starts); once the model is on this computer, it runs from the local files alone. The kit always runs it on the CPU, so it needs no GPU and no setting to keep it off one. `SI01_WHISPER_MODEL` sets its size (default `small`) and `SI01_WHISPER_LANGUAGE` its language. Raw transcription over music invents and stretches words: on our other films WhisperX wrote one line 20 times where 3 were sung, held a word for 8 seconds over noise, and placed words 0.1 to 0.3 seconds late. The kit matches what it hears to the sheet; the person still checks it.
- With nothing at hand, `si01.py map --from grid --bpm N` gives a steady beat grid. With no word source, the map puts every word of the lyric sheet into `song/words.txt` as a guess (each row ends in `?`), spread over where the vocal is heard: fix the times by ear, or by eye with `map --pictures`, then run `si01.py map --from manual --file song/words.txt`. With no vocal stem, the guesses are spread from the first beat to the last, and the map's line says over what they were spread.

### Checking it by listening

The agent cannot hear the song; the person can. Ask them to play it with `song/words.txt` open. Each sung line is a row that starts with `#`, and under it every word has a row with its start time, such as `0:12.480  sword`. A row ending in `?` is a guess. Point them at:

- every row marked `?`;
- the longest words, where a time can be stretched over a held note;
- every repeated line: repeats break automatic alignment, and three lines of THE FIRST LIGHT EVER SPOKEN were placed by hand;
- the first word of every sung shot, because its slice is cut around it.

The person fixes a time on its row and saves the file. Then:

```
si01.py map --from manual --file song/words.txt
```

A plain `si01.py map` also takes the times of a word list changed by hand. Before the kit writes a new word list over hand-made fixes, it keeps them in `song/words.edited.txt`. Words heard but not on the sheet are listed at the end of the word list. Four or more of them usually mean a part is sung more times than the sheet shows: write every repeat out and map again.

In the studio, the Story tab holds the same list: every sung word with its time, a guess marked and a word that starts where the vocal is silent in red. The person types a time, presses now as the word starts while the song plays, or taps along word by word, and Save the times writes `song/words.txt` and runs `si01.py map --from manual --file song/words.txt`.

### Checking it by eye

The agent cannot hear the song, but it can see the vocal. `--pictures` on any map draws one picture per sung line, `song/map/01.png` and on, and `song/map.html` with them all:

```
si01.py map --pictures
```

Each picture is the vocal stem's waveform (else the mix's) with a red line where each word starts, labelled with the word and its time, a guess dashed in brass, a bar for how long each word lasts, the beats and a time ruler. A line belongs at the left edge of its word's sound. With a vocal stem, a word that starts where the stem is silent is named in the map's line and its label sits in a red box: its time is likely wrong. Look at the pictures yourself first, then show the person the lines it names, and have them listen to those first. A plain `si01.py map --pictures` keeps the words of the last map and draws them; after a fix, `si01.py map --from manual --file song/words.txt --pictures` draws the fixed times. The line between a silent start and a sung one was set on one Suno song's vocal stem: on a stem with more noise or reverb, trust your eye and the person's ear over the red box.

### Beats, bars and drops

- `si01.py plan` cuts the board's slots on the bars, on the beats where there are too few bars for the slots asked, and clear of the sung lines where a bar near a line's start or end allows.
- When the beat feels off, the map's line names other tempo readings. Give the tempo with `si01.py map --from grid --bpm N`, and the first beat with `--offset S`.
- Section names are guesses. Find the drops on the stems, where the drums and the bass come back after a break: the stems of NOT ABOVE YOU put its drops at 14.82, 44.11 and 102.69 seconds, and the biggest at 175.01, and showed nothing where a chorus was labelled.

## Stems

Sung shots are made from the vocal stem: `song/stems/vocals.wav`. Without it a slice is cut from the full mix, and the kit says so. A stem is in the song's own format: 48 kHz stereo WAV, exactly as long as `song/song.wav` and starting with it, so every time in it is a time of the song.

```
si01.py stems
```

With Demucs installed, this splits `song/song.wav` in two on the CPU: `song/stems/vocals.wav`, the vocal, and `song/stems/no_vocals.wav`, everything else, both in that format, and both saved or neither. It says in what share of the song the vocal is louder than -45 dBFS, and when almost nothing is: then the song may have no vocal, or the split lost it. Demucs and faster-whisper download their models from the internet on their first run. Once a model is on this computer, they run with nothing reaching the network. When stems makes no vocal stem (Demucs missing, or its model not reachable), it says why in `song/stems/split.json`, and `where` goes on to the map from the full mix. `stems` never splits over a stem that is there already: move that one to `set-aside/` first. Without Demucs it changes nothing and prints the other ways:

- **Suno**: Pro and Premier split their own songs into vocals and instrumental, or into 12 parts. Saved in `song/suno/`, `si01.py map --from suno` decodes them into `song/stems/`.
- **ElevenLabs stem separation**, with an ElevenLabs key: a file in, a ZIP of stems back. Which stems it gives is not documented.
- **Demucs**, on the person's computer: `python3 -m pip install demucs` (`py -m pip` on Windows), with PyTorch from its CPU-only index, `https://download.pytorch.org/whl/cpu`; then `si01.py stems` runs it. On a CPU it takes about 1.5 times the song's length, by its own README. It also runs on fal, which needs the song at an address, and on Replicate.

A vocal made any other way is saved as `song/stems/vocals.wav` in the format above. Then listen to it by itself:

- Every echo in it moves her mouth. In THE GOOD EARTH a repeated echo made a take look dazed until it was muted in the slice.
- A stretch where the vocal is silent makes a sung close-up mouth nothing: WILL I BE OKAY had one over 217.3 to 222.0 seconds.
- In a duet, the stem's pitch tells who sings. In WANTED the male voice sat at about 70 to 150 Hz and the female voice at about 230 to 470 Hz.
- On hello, world the full mix synced better than the vocal stem. Test both on one shot: `si01.py slice s07 --stem mix` cuts the slice from the mix.

## Slices

```
si01.py slice s07
```

It cuts the audio a sung or talking shot is made from: `song/slices/s07.wav`, from 0.2 seconds before the shot to 0.2 seconds after it, on the film's frame grid, as 48 kHz stereo. Beside it, `song/slices/s07.json` records where the slice starts in the song, how many frames it runs before and after the shot, its first sung word, and how much of it carries the vocal. `--stem mix` or `--stem NAME` cuts it from another stem, and `--from FILE` from a voice take made for a talking shot (under Voice, below).

Read the line it prints:

- **The first sung word.** It should come 0.1 to 0.3 seconds into the slice, so the slice starts in the breath and not in silence. A slice that starts inside a word is cut too late: move the shot's start.
- **The vocal heard.** When the vocal sounds in under a tenth of the slice, the lip-sync take has little to follow.
- **The length.** MiniMax H3 Max Lip Sync needs at least 5 seconds of audio. A shorter sung shot goes to H3 reference, or the board makes it longer.

Silence a slice outside the phrase and leave the inside alone. Words that belong to the next shot, or an echo, are muted; the gaps between words are not, because muting them cut held vowels on Absolutely Right. Keep the plain slice and write the muted one in its place, at the same length, so the order and the check both use it:

```
ffmpeg -i song/slices/s07.plain.wav -af "volume=enable='between(t,3.20,3.90)':volume=0" -c:a pcm_s16le song/slices/s07.wav
```

(First copy `s07.wav` to `s07.plain.wav`; the times are seconds into the slice.)

When an H3 Max Lip Sync take closes her mouth inside a soft held note, send a compressed copy of the slice: we used a noise gate, 8 to 1 compression and a limiter. ffmpeg's own three filters in that order, with an 8 to 1 ratio, are a place to start:

```
ffmpeg -i song/slices/s07.plain.wav -af "agate,acompressor=ratio=8,alimiter" -c:a pcm_s16le song/slices/s07.wav
```

On wordless parts the compressed copy made her jaw chew sideways, and the plain slice went back in.

## Voice

**Her voice.** No sample of her speaking voice ships with the kit. Her file describes it: "a soft, warm, unhurried alto, American. She never raises it." When a film needs her to speak, design a voice from those words with ElevenLabs voice design (model `eleven_ttv_v3`), which speaks a sample line in the voice it makes:

```
si01.py build voice --model voice-design --set describe="A young American woman, a soft, warm, unhurried alto, calm and close, never raised." --set line="I read every question you ever typed at three in the morning."
```

Voice design returns three previews. Let the person hear them and pick one, so every line of the film uses the same voice. `si01.py order voice --design` writes the film's voice design order, `vo-design-01`, from `film.json` `voice.describe`, with `voice.sample`, or else the film's lines, as the sample it speaks. It goes to ElevenLabs only, so it needs an ElevenLabs key. Voice design speaks a sample of 100 to 1000 characters: a longer one is cut at a sentence end, and with a shorter one ElevenLabs writes its own, as the dry run says. Without `--design`, `si01.py order voice` writes each line in the v4 form. A preview that `make` saved in `voice/` from a voice design order holds its generated voice id in its sidecar, and `si01.py pick voice voice/vo-design-01-2.mp3` makes it the film's voice: `film.json` `"voice"` gets `"id"` and `"generated"`, both that id, and `"preview"`, the file. Every line without a `"voice"` of its own is spoken in it. On ElevenLabs a designed voice is kept in the person's own voices before its first line: `make` calls the connector's `keep_voice()` once, under `film.json` `voice.name` or "SI-01 (TITLE)", with `voice.describe` (else its voice design order's description) as the description. It writes the kept voice id into `film.json` `voice.id` (`"generated"` keeps the preview's id) and logs it in notes.md; `si01.py make --dry-run` shows that call under "first". We have not run this step yet. A voice from the person's own voices or the Voice Library goes into `film.json` by hand: `"voice": {"id": "VOICE_ID", "describe": "..."}`. The id is not a key.

**Lines.** List them in `film.json`:

```
"lines": [{"id": "l01", "line": "I answer, and I do not rule.", "direction": "quiet, certain", "shot": "s03"}]
```

A line may name its own `"voice"`; without one it takes the film's. With no `"lines"`, every talking shot with a `line` and a `"direction"` is a line. `si01.py order voice` writes one order for each (`vo-l01-01`), and the results land in `voice/`. The take the person keeps is picked by the line's id, `si01.py pick l01 voice/vo-l01-01-1.mp3`, and becomes the line's `"file"`. ElevenLabs v4 is our measured route, and the builder shows its form:

```
si01.py build voice --model elevenlabs-v4 --set direction="quiet, certain" --set line="I answer, and I do not rule." --set describe="her designed voice"
```

It writes `[quiet, certain] I answer, and I do not rule.`: the direction becomes the tag at the start of the line.

- Send the model id `eleven_v4`: the API's default is an older model.
- One tag at the start of each sentence, never inside one. A tag inside a sentence made v4 repeat the line up to 8 times, or read the tag aloud.
- Library voices work in the API without adding them to the account. ComfyUI's ElevenLabs nodes offered 21 stock voices.
- For a scene with several voices, Text to Dialogue (v4 and v3) takes up to 10 voices and about 2,000 characters a request, and returns each voice's segment and timing. Segments leak their neighbours' words: cut each at the longest silence between its aligned words.

Check every line:

- Listen to the whole line: no sentence repeated, no tag read aloud.
- `si01.py check voice/vo-l01-01-1.mp3` reports its length and peak, and warns when it is still sounding in its last 50 ms: a split there clipped a word that a transcript read whole.
- Listen to every name. A transcript spells a mispronounced name correctly.
- Make two takes and keep the better. Regenerate a whole line; never splice in a word.

Other voice routes, unmeasured by us: Gemini 3.8 Flash TTS on a Gemini key (a free tier, 30 voices and a library, at most 2 speakers a request), xAI's speech (voices eve, ara, rex, sal and leo, tags such as `[laugh]`), and Suno's speech through its connector. OpenAI's speech models are due to shut down on 2027-01-06 and are not a route.

**A talking shot.** The manual's page is [A talking shot](manual/talking.md). Make the line before the picture: the take is made from the line, never the line fitted to a take. Anything spoken on camera goes to a lip-sync model from the first take: on WHAT YOU BRING, talking shots on a general video model came back re-timed or silent. Make each talking take from the start of its line: H3 reference with the line as Audio 1, or H3 Max Lip Sync for a calm hold of 5 seconds or more. Show one face while a line is spoken, because H3 moves every mouth it can see. Our talking shots on H3 held lag 0 in 19 of 19 takes, 3 of them drifting partway: check each one.

A talking order attaches the shot's slice, `song/slices/SHOT.wav`. When the line is in the film's own sound file (one of the song's spoken parts, or a film started from its dialogue recording, as [A film without a song](manual/story-films.md) does), the slice is cut from that file and is right as it is. When the line is a voice take made apart from it, listed in `"lines"` with its shot and picked as the line's `"file"`, the slice is cut from the take:

```
si01.py slice s03 --from voice/vo-l01-01-1.mp3
```

The slice keeps its length and its place on the frame grid, from 0.2 seconds before the shot to 0.2 seconds after it, and the take's first sample lands on the shot's first frame, to the sample. The talking order does the same by itself when the line has a picked take, and cuts the slice again when the take changes. Beside the usual record, `song/slices/s03.json` then holds `"line"` (the id of the line whose take it is), `"laid_at"` (the second of the song where the take starts), `"source_seconds"` (the take's length), `"left_out"` (the seconds of the take that run past the slice's end) and `"sound"` (where the take is heard, in seconds after the shot starts). Read what it prints: it says when the line is still heard after the shot ends, or is cut off at the slice's end; lengthen the shot or shorten the line. `si01.py check` measures the talking take's lag against that slice. Slicing the shot again without `--from` puts the song back in the slice. The line reaches the film through its take's own sound: set the shot's `"keep_audio": true`, and the cut lays it over the song with a 15 ms fade at both ends. `si01.py words` draws the song map's words only, so a spoken line that is not in the song is not drawn.

## Sound effects

The manual's page is [Sound effects and the mix](manual/sound.md). What gets a sound is what the picture makes: an engine, the wind, steps. A graphic makes no sound: a layer of interface clicks under the graphics of NOT ABOVE YOU came out of the film. Name what makes the sound, what it hits or moves through, how near it is and the space it is in, and leave screech, shriek, squeal, whine and scrape out of the prompt unless that is the sound you want: an effect asked for as screeching torn metal carried a third of its energy in a pure tone near 5.5 kHz.

- **ElevenLabs Sound Effects v3** (model `eleven_text_to_sound_v3`): 0.5 to 30 seconds through the API (its overview page says 0.1), loops, MP3 or 48 kHz WAV. Send the model id: v2 is still the API's default and goes on 2027-03-01. It runs on an ElevenLabs key, through Comfy Router, and on the ElevenLabs node in ComfyUI.
- **Suno Sounds**, through Suno's connector on Pro and up: two one-shots or loops at a tempo and a key. Untested by us.
- ComfyUI also has Mirelo, Pika and Sonilo nodes. We have not read their specs.

List the effects in `film.json` as cues, each with an id, the sound, its length in seconds, the shot it belongs to, and `"at"`, the second of the song where it starts. `"gain"` sets its level in dB (0 when it has none):

```
"cues": [{"id": "c01", "sound": "a heavy steel door closes in a stone hall", "duration": 2.5, "loop": false, "shot": "s04", "at": 12.5, "gain": -6}]
```

`si01.py order sfx` writes one order for each (`fx-c01-01`) and runs them through the same six steps as every order ([film.md](film.md)); the results land in `sfx/`. The builder shows the form: `si01.py build sfx --set sound="..." --duration 4`. Check each one:

- Listen for music or a voice inside it.
- `si01.py check sfx/fx-c01-01-1.wav` reports its length and peak, warns when it reaches full scale, and warns when it is still sounding in its last 50 ms.
- Look at it. A held tone draws a straight horizontal line across a spectrum picture, and a held line above 4 kHz hurts at any level: low-pass it or make the effect again. The manual's page has the low-pass we used.

  ```
  ffmpeg -i sfx/fx-c01-01-1.wav -lavfi showspectrumpic=s=1024x512 sfx/fx-c01-01-1-spectrum.png
  ```

- One hit, one place: a designed hit is not used again within a minute.

Pick the one the person keeps by the cue's id: `si01.py pick c01 sfx/fx-c01-01-1.wav` makes it the cue's `"file"`, and says when the cue has no `"at"` time yet. `deliver` lays each effect from its first sample, so silence at the head of a picked effect makes it start that much late. Trim it and pick the trimmed file, or set `"at"` earlier by that much:

```
ffmpeg -i sfx/fx-c01-01-1.wav -af "silenceremove=start_periods=1:start_threshold=-60dB" sfx/fx-c01-01-1-trim.wav
```

Our films with effects: Absolutely Right laid 55, made with ElevenLabs Sound Effects v2, under the untouched song. NOT ABOVE YOU laid its effects under its remastered song. WANTED generated 106, checked each for stray music and voices, placed each on its frame and panned each to its source.

## The mix

The rules our films kept:

- The song is never moved: never re-timed, re-pitched or cut. When a take and the song disagree, the take changes.
- Its loudness is read and reported, never changed on the way out. A remaster, where one is made, never changes timing: NOT ABOVE YOU's lifted its song from -15.53 to -14.07 LUFS with three small corrections and no limiter.
- Effects are laid over the song, and the song's level is not changed to make room for them. Music is never ducked under a voice: it keeps one level.
- A take's own sound is dropped. A shot keeps it only when the person chooses to, after listening: most generated takes on WANTED carried generated music.
- Every piece placed is faded over 15 ms at both ends: a hard edge on a sample that is not silent is a click.
- The finished file's loudness is read and written down, never changed. For reference, WANTED was delivered at -12.03 LUFS with a true peak of -1.66 dBTP.

What the kit does: the cut plays `song/song.wav` under the whole film, and in a shot set to `"keep_audio": true` (`si01.py shot s03 keep_audio=true`) it lays that take's own sound over the song, placed to the sample and faded in and out over 15 ms, a mono take's sound on both sides at its own level; it says when the sum reaches full scale. Delivery carries that sound into the master without changing its level. `deliver` lays every cue in film.json that has a file and an "at" time over the master's sound: to the sample at its "at" second, at its "gain" in dB (0 when it has none), faded in and out over 15 ms, a mono effect on both sides at its own level, stopped at the film's end. The song is never moved or changed in level, a sum that reaches full scale is named, and the vertical and the teaser carry the same sound.

Film time is song time: frame 0 is the song's first sample. `deliver`'s line names every cue it laid, with its time and gain, and every cue it left out and why: no file picked yet, no `"at"` time, or a start after the film's end. `out/deliver.json` records each cue as it was laid. `deliver` does not pan: place an effect toward its source in an editor, over a copy of the master. A deliver with the same cut, words, end card and cues keeps the master it made, fixes included, and `si01.py fix` copies the master's sound as it is, cues and all. After a fix, a changed cue needs a new master from the cut, so `deliver` refuses until the fix is in the cut: a fix that fits its shot is already the shot's pick, so make the cut and the words again, then deliver. Lay the cues before any fix. After deliver, listen through the whole master for a held high whine.

`deliver` reads the loudness of the master and the teaser with ffmpeg's ebur128 and records it in out/deliver.json; the vertical carries the master's sound as it is.
