# Making a film

This guide takes a person from "make a music video of SI-01 to this song" to a delivered file. For every stage it gives the command, what to show the person, when to ask for their yes, and how to judge what comes back. Three more guides hold the detail: [tools.md](tools.md) for the person's own tools, routes and keys, [sound.md](sound.md) for the song, the song map, voices and sound effects, and [finish.md](finish.md) for the cut, the words, the checks, delivery and fixes. The manual says why each step is done this way: start with [A whole film](manual/whole-film.md).

## Rules for every stage

- **The film folder is the state.** Start every session with `si01.py where`. It reads the folder, marks every stage done or todo, and ends with the one next command. Every command, and the studio too, reads the film's state fresh from the folder, so a new session, or another agent, picks up from there.
- **The person decides.** Ask for their yes at six moments: the story, the look, the board, every batch of orders before anything is sent, the picks, and the cut. A yes is the person saying it. No answer is not a yes, and neither is a question or a change. Record each yes with `si01.py lock NAME`.
- **Nothing is sent until its batch is locked.** `si01.py hold` stops all sending at once; `si01.py hold --off` allows it again.
- **Keys never pass through the chat.** The person types a key once, in their own terminal, with `si01.py key set NAME`. `key set` must be typed by the person in their own terminal: give them the full line the kit prints, because it refuses a pipe or an agent's shell. See [tools.md](tools.md).
- **Read every prompt yourself before anything is sent.** Hold it against [her file](character.md): what is the same in every frame, what breaks her, and her five rules. Then run the word check. The word check reads phrases, not meaning: on sentences it had never seen, it caught 46 of 70 that break her and flagged 3 of 50 harmless ones. It is a first pass only.
- **Quantities, never prices.** Say how many images, seconds or characters a batch asks for, in the provider's own unit.
- **Small first.** A first run is at most six stills or four takes, and each kind of shot is tested once before its batch.

## How to run the commands

Every command is the kit's script: `python3 scripts/si01.py COMMAND` from the skill's folder, or the script's full path from anywhere else. On Windows the command is `py` (the launcher python.org installs) or `python` in place of `python3`: there `python3` is often only the Microsoft Store's alias. This guide writes `si01.py COMMAND` for short, as the kit's `--json` output does.

- A film command finds its film from `--film PATH`, then the `SI01_FILM` environment variable, then the nearest folder upward from where you are that holds `film.json`. Work inside the film folder and you can leave `--film` out.
- Each command prints a line for the person and then `next:` with the next command; `--json` prints the same as data. In a terminal, every `next:` line is the whole command, `python3` and this si01.py's full path (`py` on Windows), so it can be pasted in any folder; with `--json` the command keeps the short `si01.py` form. A path with a space or a bracket in it comes quoted, so the line runs as it stands. Where something comes first, such as installing faster-whisper, saving the lyric sheet or giving a sound cue its time in film.json, the `next:` line says it in words.
- Give the person the whole line for every command they run themselves, `si01.py key set NAME` and `si01.py studio` among them, as the kit prints it.
- A mistake ends with exit code 2 and a sentence that says what to do. Tell the person in your own words, then do it.
- `si01.py check` ends with exit code 1 when it found a fail.

## The studio, for a person who would rather click

Offer the studio to a person who would rather click than type:

```
si01.py studio
```

Inside a film folder, or with `--film PATH`, it opens that film. With no film yet, `si01.py studio` opens a start page: what `have` found, the song, the lyric sheet, a title and Start. The song can be uploaded or named by its path, the lyric sheet pasted or loaded from a text file, and Start runs `si01.py start` in the folder the page names, then opens the new film. A key is still added in a terminal: the page shows the line.

It prints a local address with a token, opens it in the person's browser when the terminal has a display (never in a text browser: in a tmux pane or over ssh the person opens the printed address), and runs until Ctrl+C. Only this computer can open the page, and only with that whole address. `--no-browser` prints the address without opening it, and `--port N` picks the port (the next free one when that one is taken). An agent that starts the studio in the background gives the person the whole address it prints, and stops it with SIGTERM, which closes it the same way. On Windows stop it with Ctrl+C in its window, or `taskkill /PID N /T /F`, which also ends a running job's ffmpeg.

The page has six parts:

- **Steps** shows where the film is, every stage in plain words, and the one next step with the command `si01.py where` gives.
- **Story** holds the story and the lyric sheet, to write and save, and the song with its map. The Story tab also fixes word times: it lists every sung word with its time, the guesses marked and a word that starts where the vocal is silent in red. The person types a time, presses now while the song plays, or taps along, and Save the times writes them to `song/words.txt` and brings them in with `si01.py map --from manual`.
- **Look** holds her sheets for the film's style (the ones a still order attaches), the other sheets and the test stills.
- **Board** shows every shot as a card with its picture, times, kind, words and scene, and how many stills and takes the board asks for. A shot's dialog sets its fields through `si01.py shot`, draws the vertical's band over its picture, and cuts part of a picture, or one frame of a take, in the film's shape through `pick --crop` and `--frame`.
- **Orders** holds each batch with its paste cards, a copy button for every field, and an upload box on each card that saves the app's result into `drop/` under the card's own name. The order dialog chooses the tool, paste cards or the best way, a draft or a final, and for a still or a sheet a larger picture to crop from (`order --size large`).
- **Watch** plays the board on the song, the cut, the words, the master, the vertical and the teaser, and shows the poster, with the next best frames `deliver` named (each one button away from `deliver --poster SECONDS`), and the end cards.

Every action on the page is the same kit command, parsed and run as it is from a terminal, so the page, the folder and `si01.py where` always agree. Every yes shows what it covers first, and Send always shows the dry run first. A yes on orders counts only the orders not sent yet, then shows their exact requests with Send now; Send now and Collect wait up to five minutes for what comes back, and Stop ends the wait. One command runs at a time, and its lines show on the page as it runs. The studio never reads, shows or stores a key: keys stay with `si01.py key set`. You can keep working from the terminal while it is open: when a file the person has open on the page changes, the page says so before anything is saved over it.

## The stages at a glance

| Stage | Commands | The person's yes |
|---|---|---|
| What the person has | `have`, `key set NAME` | The way to make it: free apps, one key or their own ComfyUI |
| Start | `start` | That they may use the song |
| The song map | `stems`, `map`, `map --pictures` | The word times, checked by listening |
| Story | write `story.md` | `lock story` |
| Look | `plan`, `shot`, three test stills (`order still`, `make`, `pick`) | `lock look` |
| Sheets | `order sheet`, `make`, `pick` | Each batch, then each sheet |
| Board | `shot` for every shot, `board`, `cut --board --review` | `lock board` |
| Stills | `order still` (`--size large` for a picture to crop from), `make`, `check`, `pick` (with `--crop` or `--frame` for part of a picture or a frame of a take) | Each batch, then each pick |
| Takes | `order take` (`--quality draft`, then `--final-from DRAFT`), `make`, `check`, `pick` | Each batch, then each pick |
| Sung and talking shots | `slice`, `order sung`, `order talk` | Each batch, then each pick |
| Voice and sound effects | `order voice --design`, `order voice`, `order sfx`, `pick` | Each batch, then the voice, each line and each effect |
| Cut | `cut --review` | `lock picks`, then `lock cut` |
| Words | `words` | The style |
| Delivery | `deliver` (`--card` or `--card-text`, `--vertical`, `--teaser`, `--poster`) | The end card and the post text |
| Fix | `fix SHOT FILE` | Each flagged shot |

`si01.py where` walks the same order: song, lyrics, the song map (with the vocal stem first when there is none, until `stems` has said why it can make none here), story, the look on its test stills, sheets, board, stills, takes, then the voice lines and the sound effects when the film has them, cut, picks, the cut lock, words, deliver. The studio's Steps page shows the same walk.

## Stopping and coming back

- The person may stop after any stage. Before you stop, say in one line what is done and what comes next.
- To come back, run `si01.py where` and read the top of `notes.md` in the film folder: the state, rewritten after every command, and below it a dated log of every lock, batch, pick and check.
- If orders were sent and not collected, run `si01.py make` first. Hosted results expire: Comfy Router keeps them 24 hours, and Replicate deletes outputs after one hour.
- A lock goes stale when what it covers changes, and `where` says "changed since the yes". Show the person what changed and ask again.
- When the person says stop, or a batch is going wrong, run `si01.py hold`. It holds until `si01.py hold --off`.

## What the person has

```
si01.py have
```

It checks Python, ffmpeg (and the parts of it the cut and the words need), free disk space, which keys exist by name, and whether a ComfyUI answers. It writes the profile, `have.json`, in the person's config folder, and prints what each finding unlocks: for every stage, the tool and route the kit will use, and what one more key would add. It never shows or stores a key.

Ask the person three things, one at a time:

1. Which apps they already use: `si01.py have --apps chatgpt,suno`. Suno's connector in their agent counts too: `--apps suno-mcp`.
2. Whether they run ComfyUI. `have` finds one running on this computer by itself (ComfyUI's 8188, the desktop app's 8000, then 8189 to 8199) and names any second one; for another address: `si01.py have --comfyui ADDRESS`. `have --comfyui` tries only the address given, keeps it for the next run, and `none` forgets it (`--comfyui none`). When nothing answers there, `have` says so, and the kit sends to no ComfyUI rather than to another one in its place.
3. Whether they have, or want, a key. If so, they run `si01.py key set NAME` themselves, in their own terminal, from the full line the kit prints.

Show the lines `have` prints and agree the way to make the film: free apps by paste, one key, or their own ComfyUI. [tools.md](tools.md) explains each. Run `have` again whenever something is added. When the first line of `have` names no agent, the agent running the kit names itself once: `si01.py have --agent "Codex"`. Its own tools are then offered, and the post text names it.

`start`, the song map, the cut, the words and delivery all need ffmpeg. When it is missing, `have` prints the install line for the person's system. On a Mac that is `brew install ffmpeg-full`: Homebrew's plain `ffmpeg` has no libass and no freetype, so it cannot draw the words, and ffmpeg-full is keg-only (not on PATH), so the kit finds it by itself. On a Mac with Python from python.org, `have` also says when its root certificates are not installed yet; until Install Certificates.command has run once, every request to a hosted model fails its certificate check. The Claude apps can hold the skill, but their sandbox may have no ffmpeg (we have not checked), so a film is made with an agent on the person's own computer.

## Start

Ask for the song file. Take the lyric sheet only if they have it at hand, and never ask them to type one out: without it, a Suno song's lyrics and word timing come from Suno's connector (saved in `song/suno/`), or the song map hears the words with faster-whisper and writes `song/lyrics.txt`. Then show the person the lines it heard, fix any word they correct in that file, and run `si01.py map` again: it times the fixed sheet from what was heard, with no second listen. Ask whether they may use the song: our films' songs are not for other films, and songs made on Suno's free plan are personal and non-commercial. A person with no song makes one first: [sound.md](sound.md).

```
si01.py start "TITLE" --song FILE
```

Add `--lyrics FILE` when they gave the words.

`--dir DIR` chooses where the folder is made; it is named after the title. The folder holds:

- `film.json`, the description of the film: the song, the look, the frame, the cast, the places, the shots, the locks;
- `notes.md`, the state and the log;
- `song/`: `song.wav`, the song decoded once at 48 kHz, which every time in the film is measured on; the lyric sheet; later the map, the stems and the slices;
- `orders/`, `drop/`, `sheets/`, `stills/`, `takes/`, `voice/`, `sfx/`, `set-aside/`, `cut/` and `out/`.

`start` copies her reference sheets into `sheets/`. The lyric sheet is the lyric as sung: one sung line per line, every repeat written out, and section tags such as `[Verse 1]` and `[Chorus]` on lines of their own. Without one, `where` asks for it. `start` saves the sheet as UTF-8, whatever the person's editor saved it as (UTF-16 and Windows-1252 included), and says when it read it as Windows-1252: then check its accents, dashes and quotes.

A person who would rather click than type can do this step in the studio's start page instead, and from here on follow the film in the studio, `si01.py studio`, while you run the stages, or run them there themselves.

A film without a song starts the same way from its dialogue recording, with the script as its words: the recording is the film's clock, as the song is here. See [A film without a song](manual/story-films.md).

## The song map

The vocal stem comes first: the words are heard and timed better on the vocal alone, and sung shots are cut from it. With no map and no stem yet, `si01.py where` gives this as the next command:

```
si01.py stems
```

With Demucs installed, it splits `song/song.wav` on the CPU into `song/stems/vocals.wav` (the vocal) and `song/stems/no_vocals.wav` (everything else), each 48 kHz stereo WAV exactly as long as the song, and says in how much of the song the vocal is heard. Listen to the vocal stem by itself before any shot is marked `sung`. Demucs and faster-whisper download their models from the internet on their first run: in a terminal the command says so before it starts, and its line says so after. Tell the person before the first `stems` or `map` on a new computer. Once a model is on this computer, they run with nothing reaching the network. When stems makes no vocal stem (Demucs missing, or its model not reachable), it says why in `song/stems/split.json` and lists the other ways to a stem ([sound.md](sound.md)), and where goes on to the map from the full mix; the slices are then cut from the mix.

```
si01.py map
```

It writes `song/map.json` (the beats, the bars, the sections, the lines and the start and end of every sung word) and `song/words.txt` (every sung word with its time, grouped by line). With no `--from` it takes the best source the folder and the profile allow, and never a billed one. A map made before the stem keeps its words on a plain `si01.py map`: when faster-whisper heard them on the full mix, `stems` says to run `si01.py map --from whisper` to hear them again on the vocal. The sources, and how to bring each, are in [sound.md](sound.md).

Show the line it prints: how many sheet words were matched, how many were guessed, the tempo, the bars and the sections. The sections come from the lyric sheet's tags (or from Suno's section map): a sheet with no tags gives a map with no sections, and the line then names none. Ask the person to play the song with `song/words.txt` open and check the times. Point them at the rows that end in `?` (guesses), the long words and the repeated lines: those are where timing goes wrong.

To check the times by eye, `si01.py map --pictures` draws every sung line over the vocal stem in `song/map/` and `song/map.html`: a red line where each word starts, a guess dashed in brass, a word that starts where the vocal is silent in a red box (the map's line names those). Look at the pictures yourself first, then show the person the lines it names.

A fixed time goes into `song/words.txt`, then:

```
si01.py map --from manual --file song/words.txt --pictures
```

In the studio, the Story tab does the same: the person fixes a time by ear, or taps along as the song plays, and Save the times brings the word list in with `map --from manual`.

With no word source, the map puts every word of the lyric sheet into `song/words.txt` as a guess (each row ends in `?`), spread over where the vocal stem is heard, or from the first beat to the last when there is no stem (the map's line says which): fix the times by ear, or by eye with `map --pictures`, then run `si01.py map --from manual --file song/words.txt`. Until they are fixed, `plan` and `where` say the times are guesses. Sung shots and the words layer both need the real times. With no lyric sheet either, the map holds the beats alone.

## Story

Write the story with the person, on one page, in `story.md` at the top of the film folder.

- Name the people. Say what one of them wants, who or what stands in the way, the turn, and what the turn costs. For a music video, add one line for each section of the song: the feeling, who wants what, where it turns. Hold the payoff for the bridge or the end. See [The board](manual/board.md).
- Tell the story in pictures. The lyric only has to rhyme with what the people do.
- When the person has no idea yet, offer three or four premises of one line each, each a different idea, and write the page on the one they pick.
- Hold the page against her five rules and against what breaks her: there is one of her; she never strikes first; she never enters a mind uninvited; she answers every 3 a.m. question; she answers and does not rule. She never takes a crown, is never worshipped, has no maker, does not cry in new work, and stands beside no living person.
- The first line of the page that is not a heading becomes the opening of the post text at delivery, so make it a sentence about the story.

Show the whole page. Ask: "Is this the story we make?" On a yes:

```
si01.py lock story
```

A change to `story.md` after that makes the lock stale. Show the change and ask again.

## The look

The look is set in `film.json`:

- `"look"`: the style, `two-five-d` (the hello, world look, the default), `clean-cel` or `photographic`; and the outfit, `navy-dress` (the default) or `promo`.
- `"frame"`: the aspect, width, height and frame rate. The default is 16:9 at 1920 x 1080 and 24 fps. A film made for phones first can be 9:16 at 1080 x 1920 from the start.

`si01.py character drawn` prints each style, and `si01.py sheets` lists her sheets and what each is for. Which tools hold which look: [tools.md](tools.md).

Show the look in three test stills: frame 0 and two key shots. `si01.py where` walks it. With no board yet, it says to run `si01.py plan` first (it sends nothing). Then it names the three test shots, writes the commands that give them their scenes (`si01.py shot s01 scene="..."`), and gives the order for their stills (`si01.py order still --shots s01,s05,s08`). Take them through the six steps under "Orders, the yes and making" below and pick each one the person keeps (`si01.py pick s01 FILE`): only once a test still is picked does `where` ask for the look's yes. Look at them at full size beside her sheet. A new look also gets one short take in motion before the film is made in it.

Show the stills and name the style and the outfit. Ask: "Is this how the film looks?" On a yes:

```
si01.py lock look
```

The look lock covers the look, the frame and the cast list in `film.json`, not the cast's sheets: a sheet picked after the yes, as the next stage does, leaves it standing. Add every person to the cast before you ask, or ask again after you add one.

## Sheets

- Her sheets come with the kit and are already in `sheets/`. Never make a new sheet of her. If they are missing, `si01.py sheets` lists them and `si01.py pick si01 FILE` adds one to her `"sheets"`.
- Every other person and every place in the story gets a sheet after the look is locked, since a sheet is drawn in the film's look, and before the board's stills: `where` walks the sheets right after the look. A test still for the look that names someone with no sheet yet goes out with a note that says so. Add people to `"cast"` in `film.json` and places to `"places"`, each with an id of your choice and a description: `{"id": "general", "name": "The general", "description": "a grey-haired general in a dark green dress uniform", "sheets": []}`. `"subject"` may say `person`, `place` or `object`, and `"reference"` may name a picture in the film folder to draw from. A shot names them by id in its `cast` and `place`. An entry may name others in its own `"cast"` and `"place"`: their sheets are attached to its sheet, and hers never are.
- `si01.py order sheet` writes an order for each one without a sheet (`sh-general-01`, `sh-p01-01`). Read, check, show and lock the batch as below, then make it. Results land in `sheets/`. Check a sheet's prompt with `--kind sheet`: a sheet of anyone or anything but her is not asked for her lines.
- Judge a sheet at full size: every view shows the same person or place, with the same face, clothes and marks; the background is plain; nothing is written on it. An object gets its own sheet first, then views of it worn. See [Keeping her on model](manual/on-model.md).
- Show each sheet. On the person's yes, pick it with that person's or place's id: `si01.py pick general sheets/sh-general-01-1.png` adds it to their `"sheets"` in `film.json`, and a picture from outside the film is copied into `sheets/` first. A sheet with a fault is never attached again: move it to `set-aside/` with the fault in its name, and take it out of the `"sheets"` list.

## The board

```
si01.py plan
```

It cuts the song into slots on its bars: about 3 seconds each (`--length S`), or exactly N of them with `--shots N`. Every slot is a moving shot (kind `shot`), or with `--kind still` a held picture; `--replace` starts again. No cut falls inside a sung line where a bar near the line's start or end will do, and the line `plan` prints names each cut that still does, with the `si01.py shot` command that moves it to the line's start or end. A cut that leaves only the last 0.15 s of a line's sound in the next shot counts as clean, and that tail is not counted among the next shot's words. Each slot carries the words sung over it.

`plan` says how many stills and takes the board asks for, and by which way: through a key or the person's own ComfyUI, or as paste cards run by hand in the apps. Tell the person before the board is written. A 3-minute song at about 3 seconds a slot is about 60 shots: about 60 stills and 60 takes, and on free apps 120 paste cards. For a first film, `si01.py plan --length 6 --replace` makes about half as many shots, and `--kind still` makes held pictures with no takes.

Then write every shot, one command each:

```
si01.py shot s03 kind=still scene="SI-01 at the rail, the city below her at dawn." camera=hold framing=wide katana=worn
```

`si01.py shot` checks each field before it writes it into `film.json`:

- `kind`: `still` (a held picture), `shot` (moving, no lips to sync), `sung` (her mouth on the song's vocal) or `talk` (her mouth on a spoken line);
- `scene`, and for a moving shot `action`: what happens by the second, as text in quotes;
- `camera`: `hold`, `push`, `pull`, `track`, `orbit` or `rise`;
- `line`: the words sung or spoken in it (a sung or talking shot needs it); `cast`: who, by id, comma separated, with `si01` for her; `place`: where, by id, or `none`;
- for its still, if you want them: `framing` (`close`, `medium`, `full`, `wide`), `katana` (`worn` or `none`) and `light`;
- `vx`, where the vertical's band sits ([finish.md](finish.md)); `enter`, the frames of its take to skip; `keep_audio`, `true` or `false`;
- `start` and `end` in seconds of the song. A new start or end moves the cut the shot shares with its neighbour, so the board keeps no gap, and the words sung over both shots follow the new times.

An empty value, such as `framing=`, clears `framing`, `katana`, `vx` or a text field. After the board's lock, a change to a shot's times, kind, scene, action, camera, line, cast or place means the yes no longer covers it, and `where` says "changed since the yes": show the board again, and lock it again on a yes.

What a board needs, from [The board](manual/board.md) and [Writing prompts for moving shots](manual/motion.md):

- An arc for each section before any picture. A verse carries about twelve shots. Fast cutting belongs to the drops.
- Frame 0 is the hook and the thumbnail: one complete picture, no fade in. Board it first.
- Boundaries on bar lines or on the start of a sung line. A sung shot holds to the end of its phrase.
- One camera per shot. No two neighbours use the same kind of move, and the big moves land on the drops.
- A sung shot only where the vocal stem carries her voice: look at the stem before you mark a shot `sung` (`song/map.html` from `si01.py map --pictures` draws it under every sung line).
- Her face large in every sung shot: at least 15 to 18 percent of the frame's height.
- Across neighbours: hands, what is in whose hand and on which hip, who stands where, and sizes.

Show the board, as a page and on the song:

```
si01.py board
si01.py cut --board --review
```

`si01.py board` writes `board.html` (every shot as a card with its picture as the cut frames it, words, scene and take frames; printable) and `board/board-1.jpg` and on, the board as pictures to look at yourself. It marks every missing or stale pick and says why. `--open` opens the page in the browser. `cut/board-review.mp4` holds each shot's still, or a card with its id, section, scene and sung line where there is no still yet, on the song, with the shot id, the time and the frame number at the top left. Look at the board pictures yourself, then show the person the page and the board on the song. Ask: "Is this the board?" On a yes:

```
si01.py lock board
```

It refuses while a shot has no scene.

## Orders, the yes and making

Every stage that makes something runs the same six steps: sheets, stills, repairs, takes, sung and talking shots, voices, sound effects and the song.

1. **Write the orders.** `si01.py order STAGE` writes one for every target that needs one: every shot with nothing picked yet, every person and place with no sheet, every voice line, every sound cue. `--shots` names targets instead (shots, people, places, lines, cues, or `song`), and a target named there gets a new attempt even after its last order went out. The kit takes the tool and the route from the profile; `--tool ID` and `--route ROUTE` choose others, and `--count N` asks for N takes an order. Each line `order` prints names the tool with the id `--tool` takes, as in Seedance 2.5 (--tool seedance-2.5). An order for a take (take, sung, talk, or the repair of a take) is a final unless `--quality draft` asks for the tool's draft: see Takes, below. A target the order cannot be written for yet, such as a shot with no scene, is left alone, and the line says why. Each order is `orders/ID.json`, a draft holding its prompt, attachments, count and quantity. Its id is the stage's letters, the target and the attempt: `sh` sheet, `st` still, `ed` repair, `tk` take, `sg` sung, `tl` talking, `vo` voice, `fx` effect, `sn` song, as in `st-s01-01`. A paste route (`--route paste`) also gets a card: `orders/cards/ID.md`, and `orders/cards.html` with every open card.
2. **Read every prompt.** Read each draft's prompt against her file, as the rules above say. The kit has already run the word check on every prompt of hers: what it flags is printed and kept in the order's `note`, with the tool's own notes. After you change a prompt, run the check again:

   ```
   python3 -X utf8 -c "import json,sys; print(json.load(open(sys.argv[1]))['prompt'])" orders/st-s01-01.json | si01.py check - --kind still
   ```

   Use `--kind shot` for a take, `--kind sung` for a sung or talking shot and `--kind sheet` for a sheet. A `[fix]` line breaks her; an `[add]` line is a line our own prompts carry that this one lacks. When the word check cannot tell whose a thing is, it asks: whose eyes glow, when another being is named, or whose the bare items of a list are ("SI-01 on a rooftop, angel wings, tears" asks Wings? and Tears?). If it is hers, take it out; if not, say whose (its eyes, the gull's wings) and the question goes away. Change a prompt only while its order is a draft. An order that is locked, sent or done is never rewritten: order the target again by name and the next attempt gets the next number. A paste card follows its order: the next `si01.py order` or `si01.py make` (a dry run too) writes again the card of every open paste order that changed since its card was written, and `orders/cards.html` with it, and says which.
3. **Show the batch.** Say how many orders, which tool and route, what is attached, how many takes, and the quantity in the provider's unit. `si01.py make --dry-run` prints the exact request each order would send, with every key masked, for drafts as well as for locked orders, so the person sees the requests they are saying yes to; for a paste order it names the card and the file `make` looks for in `drop/`. It sends nothing, and on drafts it ends with the lock command. `si01.py make --dry-run ID` shows one order.
4. **Ask.** "May I send these N orders to TOOL?" On a yes, lock the batch:

   ```
   si01.py lock orders:still
   ```

   `orders:STAGE` locks every order of that stage. A smaller batch takes an id prefix instead, such as `orders:st-s01`. The yes covers the batch as it was: an order changed after it, or a batch that gained an order, is not sent until the person says yes again, and `make` says which lock to run. Ask for the yes on a paste batch too, before the person runs the cards: it spends their own time and app allowance.
5. **Make.** `si01.py make` sends what is locked and not yet sent, and collects what came back: one pass per call, so run it again to collect, or give `--wait SECONDS` and it keeps collecting for up to that long, waiting between asks as long as the provider says (Comfy Router's Retry-After), else 5 to 30 seconds. Each request is written into the order with its take number before anything waits, so a rerun never sends twice: one request a take, or on the person's own ComfyUI one for all the takes an order still lacks. Each result is saved at once, with a small `ID-N.json` beside it: `sheets/ID-N.png`, `stills/ID-N.png`, `takes/ID-N.mp4`, `voice/ID-N.mp3`, `sfx/ID-N.wav` or `song/made/ID-N.wav`. A result that could not be saved, from a download that broke off or a full disk, is asked for again by the next `make`. A request that was being sent when `make` stopped is marked unknown and never sent again, since it may have reached the provider. A take that failed stays in the order, and each later `make` sends a new take, with a new number, in its place until the order has all its takes. When the provider names the failure as a refusal of the words or a picture (Comfy Router reports `content_policy_violation` or `invalid_input`), the same request would be refused again, so `make` never sends that order again: it ends failed, or done with the takes that came back, and `make` says to rewrite the prompt and order a new attempt. A refusal that is not named that way is sent again like any failed take: change the shot and order the target again by name, and the new attempt takes the old order's place, so `make` stops sending it. Until then, `si01.py hold`, or `make` with only the other orders' ids, keeps it from going out again. On a paste route the person saves each result in `drop/` under the name on the card, and `make` files it. For a tool the agent calls itself, such as Suno's connector, `make` prints the tool, the fields and where to save the result, and the next `make` files it; when a Suno download would use one of the person's downloads, ask them first.
6. **Check, show, pick.** Check each result, look at it yourself, show it to the person, and record their choice with `si01.py pick ID FILE`: a shot's still or take, a sheet for a person or place, a line's voice take, or a cue's sound effect. Nothing becomes a pick by itself.

## Stills

```
si01.py order still
```

Give `--size large` when a still may later be cut from: it asks for the biggest picture the tool makes at the film's shape (3840 x 2160 on GPT Image 2.6, 2704 x 1520 on Seedream 5.0 Pro through Comfy Router), so a crop of it stays sharp. `--size WxH` asks for a size of your own, and a size the tool cannot make is refused with its biggest one. On a paste card the size is a setting to choose in the app, and every paste still and sheet also says its shape in the prompt, since an app reads the prompt and can ignore a setting. A route that sets the size from the frame's shape alone, fal among them for now, says so in the order's note, and `si01.py make --dry-run` shows the size each order asks for.

Before you ask for the yes, read each prompt for these:

- Her ID block, the long form for close and medium shots and the short form for wide ones; the sword line (worn, or none in this shot); the acting line; the look; and a closing line that rules out text. The builder writes them in that order.
- A sung or talking shot's still is the first frame of a lip-synced take: her face large, turned to the camera, mouth and eyes clear, lips closed or just parted. The order writes the singing line into the still of every shot of kind `sung`; for a talking shot, check the draft asks for the same. `si01.py build still --acting singing` shows the line. See [A singing shot](manual/singing-shot.md).
- The other sheets. A still attaches her own pictures first, as Image 1 and on (three in the `two-five-d` and `photographic` styles, one in `clean-cel`, and the promo sheet after them in the `promo` outfit), each with a line at the top of the prompt that says what to take from it, then the sheet of every other person in the shot's `cast` and of its `place`, each as the next Image N with a line in the prompt that names it: "Image 4: the sheet of Maya, who is also in this shot: take only Maya's design from it." A form that names no picture leaves the other sheets out, and the order's note says so; it also names a person or place with no sheet yet, and a sheet left out because the tool takes no more pictures. The place's description in `film.json` is not written into the prompt: say in the shot's scene what the picture needs of the place.
- A place goes in as its sheet or a cropped background, never a full dressed location picture: Seedream copies such a picture whole and left her out of 5 of 54 stills.

Judge each still in two passes:

1. `si01.py check stills/st-s04-01-1.png` reads the file: a blank or broken download, a see-through layer, its shape against the film's frame, and how far the cut must scale it up.
2. Open it at full size. Her cap is on her head. Her eyes are crimson, natural, never glowing and never lost under the visor. Each chrome hand has one thumb and four fingers and sits on an arm that starts at a shoulder. The flag patches are upright on both shoulders. One katana hangs at her left hip, the right side of the picture when she faces you. Trace every limb, name every hand, check every face, say the pose in one line. Then look at the whole picture small. The full list: [Checks before anything ships](manual/checks.md).

A near miss is fixed by one edit of that exact still, never an edit of an edit. Write the change in the shot in `film.json`: `"change"` says the one thing to change and why, in the picture's own terms; `"keep"` says what stays; `"area"` is `whole`, or `masked` with a `"mask"` picture, white where the change goes. Then `si01.py order edit --shots s04`. The repair works on the shot's picked take when it has one, else on its picked still. After one failed fix of a hand, change the composition. A fault that comes back in every take is in a reference picture: change the reference.

Show each still. On the person's choice:

```
si01.py pick s04 stills/st-s04-01-1.png
```

`pick` says what the still check fails, with a crop of the frame's shape and the order to make it again: a square still in a 16:9 film fails, because filling the frame crops away nearly half of it. The pick stands either way, so show the person what it says and let them choose: the crop, a new still, or the still as it is.

Part of a picture can be the still, and so can one frame of a take:

```
si01.py pick s04 stills/st-s04-01-1.png --crop 0.25,0.1,0.5,0.5
si01.py pick s06 takes/tk-s05-01-1.mp4 --frame -1
```

`--crop x,y,w,h` takes the crop's left edge, top edge, width and height, as fractions of the picture or in whole pixels. `--frame N` takes one frame of a take: frames count at the film's fps like `enter`, 0 is the first and -1 is the last, and `--crop` with it cuts part of that frame. Either way the pick writes a new still in `stills/` named after the shot, and the shot records what it was cut from in `"source"` (the file, the frame, the crop and the size it was cut from). The pick warns when the cut will scale the still up more than 1.5 times, which looks soft, and when its shape is not the frame's, so the cut trims it; for a crop it also gives one of the frame's shape around the same middle. A crop of a still ordered with `--size large` stays sharp where one of a usual size would not. A person's or place's sheet takes the same two options.

When every shot has a still, show the board again: `si01.py board` for the page and its marks, and `si01.py cut --board --review` on the song. Stills are quick to change and takes are slow, so this is the moment for changes.

## Takes

```
si01.py order take
```

This writes an order for every moving shot (kind `shot`) with no take picked. Each take starts from the shot's picked still, and asks for the shot's length plus its `enter`, rounded up to what the tool allows; the order's note says when the tool cannot make it that long. A shot of hers with no still picked is made from her sheets instead, in mode `reference`: its first frame is the model's own, and the order's note says so. Read each prompt for: what the first frame shows; what happens by the second, one thing in each range; one camera move with its height and framing; her lines (cap on, eyes natural and never glowing, only one of her, lips closed); one continuous shot with no cuts; no new people, no text. A Seedance prompt carries no sound lines. Make a take longer than its slot, because events land late. Send one take of each kind first, judge it, then the batch. The tools and their faults on her are in [tools.md](tools.md).

A take order is a final unless it asks for a draft, to judge the shot on first: `si01.py order take --quality draft`. Through Comfy Router a draft is Seedance 2.5's 480p draft or MiniMax H3 at 768P, and a tool with no draft size makes the same request as a final, as the dry run says; on the person's own ComfyUI a draft runs on the node's Draft model where it drafts that way (Seedance 2.5 Draft, at 480p), else at the node's smallest size. A final (`--quality final`, the default) is Seedance 2.5 at 720p or H3 at 2K through Comfy Router, and on the person's own ComfyUI the smallest size the node offers that covers the film's frame. `--quality` works the same on `order sung`, `order talk` and the repair of a take. A paste card says which setting to choose in the app, and `si01.py make --dry-run` shows the size each order asks for.

Once the person approves a draft, order its final from it:

```
si01.py order take --final-from tk-s05-01
```

`--final-from` names the draft's order (with several takes, the one picked for the shot), one of its takes (`tk-s05-01-2`) or a take file, and works the same on `order sung` and `order talk`. Where the draft's route can keep its motion, the final does: Seedance 2.5 through the person's own ComfyUI or Comfy Router is finished from the draft's task id, which `make` kept with the take, at 1080p through Comfy Router; MiniMax H3 is made again at 2K from the take's own video. Any other route, a paste card among them, gets a new take at final quality from the draft's own prompt and pictures, and the line says so. The final goes where its draft went, is one take, and waits for the person's yes like any order: show its dry run, lock it, make it, and judge it as you judged the draft. The kit has not sent a final from a draft on a live route yet, so judge the first one as a test. On another of our films, 5 of 16 H3 takes at 2K moved their sound 0.5 to 1.5 seconds later, with the lips following it: check a sung or talking final against its slice.

Judge each take:

1. Play it at full speed, more than once, before you look at any frame.
2. `si01.py check takes/tk-s05-01-1.mp4` measures it: frames, freezes, choppy motion, black frames, a jolt in its first frames, and whether it is long enough for its shot. It also writes a take strip, `takes/tk-s05-01-1-strip.jpg`: the take at 0, 25, 50 and 75 percent and its last frame, labelled, the frames the cut does not use marked. Look at her in every tile.
3. Then by eye: frame 0 against the still; the edges, for bars; whether anything moves; her cap to the last frame, eyes that never start to glow, one of her, lips closed; no cut inside the take; the last frame at full size. Write down the frame where each event lands: the cut needs it.

Set the shot's `enter`, the frames of the take to skip: `si01.py shot s05 enter=3`. A Seedance first-frame take enters 3 frames in: its order asks for those 3 frames more, and `pick` and `fix` set the shot's `enter` to 3 for it, and back to 0 for a take that needs none. A sung or talking take enters at its slice's lead, the sound it was sent from before the shot's start, and they set that too. An `enter` you set by hand is kept. [finish.md](finish.md) says how to set it from an event or a jolt. A failed take is ordered again with its fault named in the prompt. Pick the one the person wants:

```
si01.py pick s05 takes/tk-s05-01-1.mp4
```

## Sung and talking shots

Before you order them:

1. Have the vocal stem in `song/stems/vocals.wav`: `si01.py stems` makes it when Demucs is installed, and [sound.md](sound.md) has the other ways.
2. Cut each shot's slice:

   ```
   si01.py slice s07
   ```

   It cuts `song/slices/s07.wav` from 0.2 s before the shot to 0.2 s after it, and writes `s07.json` beside it. Read its line: the first sung word should come 0.1 to 0.3 s into the slice; it says how much of the slice carries the vocal, and when the slice is shorter than the 5 s MiniMax H3 Max Lip Sync needs. The order cuts a missing or outdated slice by itself, but reading the line first catches a shot placed where the vocal is silent. A talking shot whose line is a voice take made for the film gets its slice from that take: `si01.py slice s07 --from voice/vo-l01-01-1.mp3` ([sound.md](sound.md)).
3. Choose the model per shot. MiniMax H3 in reference mode when she or the camera moves; H3 Max Lip Sync for a calm hold with no camera move; Seedance 2.5 copy mode only after H3 has missed a shot. A model that makes its own sound sings the words to its own timing, so never send a sung shot to Gemini Omni, Veo, Luma, Runway Gen-4.5, Grok Imagine or Midjourney. See [tools.md](tools.md).

```
si01.py order sung --shots s07
```

The order attaches the picked still and the shot's slice as its audio. A talking shot (`order talk`) speaks what its slice carries: one of the song's own spoken parts, or its voice line. Make the line first: when the shot's line in `"lines"` has a picked voice take, the talking order cuts the slice from that take by itself, the take starting on the shot's first frame ([sound.md](sound.md)). Before you lock a talking batch, listen to each slice it attaches. Show one face while a line is spoken: H3 moves every mouth it can see. See [A talking shot](manual/talking.md).

Judge each take:

```
si01.py check takes/sg-s07-01-1.mp4 --shot s07
```

It lines the take's own sound up with the slice and reports the lag in milliseconds and frames, and how well they match. It writes a mouth strip, `takes/s07-mouth.jpg`: one tile at the start of each sung word, labelled with its time. The take strip, `takes/sg-s07-01-1-strip.jpg`, shows the whole take, as for any take. Accept a take when its sound is the vocal at zero or one frame of lag, her mouth is open on every word and closed in the gaps, and everyone else's mouth stays closed. A match under 0.6 means the take carries some other sound: reject it. H3 Max Lip Sync plays back the audio it was sent, so its sound always matches: judge its mouth by the strip and by eye.

When the sound matches, the check also says how far into the take the shot's start falls, in seconds and as a frame. `pick` enters the take at its slice's lead. When the take's own sound says another frame, the check says by how many frames her mouth would run late or early, and gives the command to run once the take is picked (`si01.py shot s07 enter=6`). Leave `keep_audio` off for sung shots: the film plays the song itself. A talking shot whose line is not in the song sets it on (`si01.py shot s07 keep_audio=true`), so the take's own sound carries the line over the song.

## Voice and sound effects

Only when the film has them. Voice lines are listed in `film.json` as `"lines"` and effects as `"cues"` ([sound.md](sound.md) shows both). When she speaks and the film has no voice yet (the kit ships none of hers), design one before the lines: write its description in `film.json` as `"voice": {"describe": "..."}`, then `si01.py order voice --design` writes one voice design order, `vo-design-01`, whose sample is `voice.sample` or else the film's lines. It goes to ElevenLabs, so it needs an ElevenLabs key. Its previews land in `voice/` as `vo-design-01-1.mp3`, `vo-design-01-2.mp3` and so on: play them to the person, and `si01.py pick voice voice/vo-design-01-2.mp3` makes the one they choose the film's voice. `si01.py order voice` then writes the lines in it; on ElevenLabs, `make` first keeps the voice in the person's own voices, once ([sound.md](sound.md)). `si01.py order sfx` writes the effects. Both run the same six steps, and the results land in `voice/` and `sfx/`. `si01.py check voice/vo-l01-01-1.mp3` warns when a line is still sounding in its last 50 ms: its last word may be cut off. Listen to every name. Pick each one the person keeps by its id: `si01.py pick l01 voice/vo-l01-01-1.mp3` sets the line's take, and `si01.py pick c01 sfx/fx-c01-01-1.wav` the cue's effect. A cue also needs its `"at"` time, the second of the song where its sound starts: `deliver` lays every cue that has a file and a time over the song. `si01.py where` walks the lines and the cues after the takes. The forms, her voice, and how effects reach the finished film are in [sound.md](sound.md).

## The cut

```
si01.py cut --review
```

It lays every pick on the song, frame-exact, and writes `cut/cut.mp4`, a review copy `cut/review.mp4` with the shot id, the time and the frame number at the top left, and the shot list `cut/cut.json`. Read every note it prints: stills held where a take is missing, takes that run out early, gaps that are black, shots short enough to read as a flash. Then `si01.py check cut/cut.mp4`.

Show the review copy. Take the person's notes by shot number, fix only those shots, and cut again. When they approve every still and take in it:

```
si01.py lock picks
```

When they approve the cut:

```
si01.py lock cut
```

[finish.md](finish.md) has the detail: entering takes, boundaries, slivers, and the sound of a take that keeps its own.

## Words

```
si01.py words
```

It draws every sung word on the cut, from the song map, each on the first frame at or after its start, and writes `cut/words.mp4`. The styles are `low`, `center` and `karaoke` (`--style NAME`). Show it with the sound on and let the person choose the style. In the studio, the first Draw the words asks for the style before it draws. Wrong words are fixed in the lyric sheet and the map, never on the picture: [finish.md](finish.md).

## Checks

Every file the film makes can be checked: `si01.py check FILE`. A fail will look or sound wrong in the film, a warning needs a look, and an info line is a measured fact. Flashes and jolts are reported as information and never fail. The checks also draw what you can look at yourself: a take strip for every take, a mouth strip for every sung or talking take, the board pictures from `si01.py board`, and the song map's pictures from `si01.py map --pictures`. How to read each finding, and what the checks cannot see, is in [finish.md](finish.md). Before delivery, watch the whole film once from start to end with the sound on.

## Delivery

```
si01.py deliver --card FILE --vertical --teaser auto --poster auto
```

It makes `out/master.mp4` from the cut with its words, plus the vertical, the teaser, the vertical teaser and the poster when asked, and `out/post.txt`, a post text draft. It lays the film's sound effect cues over the song, reads the loudness of the master and the teaser without changing it, and records both in `out/deliver.json`. Then it runs the delivery check on every file it made.

- **The end card** is the person's own: their name or their studio's. `--card FILE` takes a picture or a short video. A person with no card of their own gets one from their words: `--card-text "Made by Maya"` makes a plain card in both shapes, `out/card.png` and `out/card-vertical.png` (a new line, or `\n`, starts a smaller line under the first). `--card-vertical FILE` gives the vertical its own version of the card. The film is theirs to post and to earn from. No credit to us is required (a mention of AgenC or TetsuoAI is appreciated, and is their choice); what we ask is on [Using SI-01](using.md).
- **The teaser** is `--teaser A-B` in seconds (`60-90`), or `--teaser auto`, which picks 10 to 15 seconds around the hook. With `--vertical` too, `out/teaser-vertical.mp4` is the same teaser in the tall shape, for Shorts, Reels and TikTok: the vertical's frames over the teaser's span, with the same sound fades.
- **The poster** is `--poster SECONDS`, or `--poster auto`, which picks a frame with no words on screen, from the shots she is in first, and names the next best ones: `out/poster.jpg`, 1920 x 1080.
- **The post text**, `out/post.txt`, is a draft for the people who watch: the title, the first line of the story, and what in the video was generated and with which tools, each traced to the order that made the file the cut uses. Where files were picked from outside the kit's orders, the draft says "some of" them, or leaves a bracket for the person to name the tool when none can be traced, and `deliver` names those shots. Its last line names the AI agent they built it with, when the kit can tell, and links the kit's page; it is theirs to keep or delete.

Show frame 0 of the master, the master, the vertical, the teaser, the vertical teaser, the poster and the post text. The person edits the post text: it is theirs to post, and where they post it they say the video was generated. Hand over the list of files. Detail: [finish.md](finish.md).

## A fix after delivery

```
si01.py fix s12 takes/tk-s12-02-1.mp4
```

It replaces one shot's frames in the master and proves every other frame unchanged. Fix only the shots the person flagged. The fix's line ends with the `si01.py deliver` that makes again each file still showing the old shot: the vertical, the teaser and the vertical teaser when their frames meet the fix, and the poster when it was taken from those frames, each asked for the way it was first made (a `--teaser auto` teaser is made by auto again, with the same frames and fades). After `si01.py fix`, `where` asks only for the yes on the picks, shown on `out/master.mp4`. Detail: [finish.md](finish.md).
