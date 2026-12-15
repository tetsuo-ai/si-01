---
name: si-01
description: "Make work with SI-01, AgenC Studios' lead character: her ID block, sheets, the prompts her films ran, a prompt builder, the manual, and a kit that takes a song to a finished music video."
license: MIT for the scripts. SI-01, her sheets, the prompts and the lyrics follow references/using.md (see LICENSE.txt).
compatibility: Scripts need Python 3.10 or newer and no packages. Making a film also needs ffmpeg, and reaches a hosted model only with the person's own key or account.
metadata:
  author: AgenC Studios
---

# SI-01

{{summary}}

This skill is her file. It holds who she is, the prompts that made her {{film_count}} films ({{prompt_count}} of them, as they ran), a builder that writes new prompts in the same form, and the manual. It also holds the kit that takes a person from a song to a finished music video of her, with whatever tools they have.

## How to work

Paths here start at this skill's folder. From anywhere else, run the script by its full path. On Windows, run it with `py` (the launcher python.org installs) or `python` in place of `python3`: there `python3` is often only the Microsoft Store's alias.

1. **Start from her ID block.** It goes into every prompt, in the same words. Use the full block for close and medium shots and the short one for full-length and wide shots.
2. **Attach a sheet.** A model copies what it sees more faithfully than what it reads. The sheets are in `sheets/`.
3. **Build the prompt, do not improvise it.** `python3 scripts/si01.py build still --scene "..."` lays out the scene, her block, the sword line, the acting line, the look and the closing rule in the order the films used. `build shot` and `build sung` do the same for a moving shot and a singing shot.
4. **Find a prompt that worked.** `python3 scripts/si01.py find rooftop --her --kind still` searches what the films ran; put a phrase in quotes. Read one in full with `si01.py prompt ID` and keep its form. Two films, THE GOOD EARTH and ZERO, ONE, draw her to a second design with amber eyes and one chrome arm: take their form, never her description from them.
5. **Check before you run.** Read the prompt yourself against what breaks her, below. Then `python3 scripts/si01.py check FILE` says what breaks her and which of our lines it lacks. It is a word check and a first pass only: it reads phrases, not meaning. When the word check cannot tell whose eyes a phrase names, because another being is named, it asks: Her eyes glow? Say whose they are (its eyes, the drone's eyes) and the question goes away.
6. **Look at the result.** Each built prompt ends with a short list to check in the picture. The cap, the eyes and the hands go wrong first. A near miss is fixed with one edit from that picture, never with a new prompt from nothing.

Show the person the prompt, what to attach and what to check before you spend anything on a model. Where the person runs the prompt in their own app, as in the Claude apps, give each sheet's web address, not its path here: `build --json` lists them under `attach`, each with its `url`.

## Making a film

When the person wants a music video of her, or any whole film, run it as a film: one folder holds its state, the person says yes at each stage, and nothing goes to a model before they have said yes to it. A film needs ffmpeg where the scripts run, and `si01.py have` says when it is missing. The Claude apps can hold this skill, but their sandbox may have no ffmpeg (we have not checked), so a film cannot be cut there: give the person her file, the builder and the check, and make the film with an agent on their own computer, such as Claude Code, Codex or Grok Build.

1. Read `references/film.md` first. It walks every stage from the song to the delivered file: the command, what to show the person, when to ask for their yes, and how to judge what comes back. Beside it, `references/tools.md` covers their tools, routes and keys, `references/sound.md` the song, the song map, voices and effects, and `references/finish.md` the cut, the words, the checks, delivery and fixes.
2. A new film starts with `python3 scripts/si01.py have`, which says what this computer and the person have, then `python3 scripts/si01.py start "TITLE" --song FILE`, adding `--lyrics FILE` only when the person already has the words. Never ask the person to type out the lyrics: get the words yourself. A Suno song's lyrics and word timing come from Suno's connector (save them in `song/suno/`); otherwise the song map hears them with faster-whisper and writes `song/lyrics.txt` (when `have` says faster-whisper is not installed, ask the person once, then `python3 -m pip install faster-whisper`, `py -m pip` on Windows). Show the person the lines it heard, fix any word they correct in `song/lyrics.txt`, and run `si01.py map` again: it times the fixed sheet from what was heard, with no second listen. `have` finds a ComfyUI running on this computer by itself; `have --comfyui ADDRESS` tries only the address given, keeps it for the next run, and `--comfyui none` forgets it. When `have` names no agent, name yourself once with `have --agent NAME` (for example `--agent "Grok Build"`): your own tools are then offered, and the post text at delivery names you.
3. Every later session starts with `python3 scripts/si01.py where`, inside the film folder or with `--film PATH`. It prints the state of every stage and the one next command.
4. Offer `python3 scripts/si01.py studio` to a person who would rather click than type: it opens the film in their browser. With no film yet, `si01.py studio` opens a start page: what `have` found, the song, the lyric sheet, a title and Start. It prints a local address with a token and runs until Ctrl+C. It opens that address in the person's browser when the terminal has a display, never in a text browser: in a tmux pane or over ssh it opens none, and the person opens the printed address. An agent that starts it in the background gives the person that whole address, and stops it with SIGTERM, which closes it the same way. On Windows stop it with Ctrl+C in its window, or `taskkill /PID N /T /F`, which also ends a running job's ffmpeg. Every action on the page is the same kit command, every yes shows what it covers first, and Send always shows the dry run first.

At every stage:

- Ask for the person's yes on the story, the look, the board, every batch of orders before it is sent, the picks and the cut, and record it with `si01.py lock`. Before the yes on a batch, show what `si01.py make --dry-run` prints: each request as it would be sent, every key masked. `si01.py hold` stops all sending.
- In a terminal, every `next:` line is the whole command, `python3` and this si01.py's full path (`py` on Windows), so it can be pasted in any folder; with `--json` the command keeps the short `si01.py` form. Where something comes first, such as installing faster-whisper, saving the lyric sheet or giving a sound cue its time in film.json, the `next:` line says it in words.
- A key goes into the system's key store with `si01.py key set NAME`, never into the chat or a file. `key set` must be typed by the person in their own terminal: give them the full line the kit prints, because it refuses a pipe or an agent's shell.
- Read what each command prints and act on it. After `si01.py fix`, `where` asks only for the yes on the picks, shown on `out/master.mp4`. `pick` says what the still check fails, with a crop of the frame's shape and the order to make it again. `plan` says how many stills and takes the board asks for, and by which way.
- Read every prompt against what breaks her before the word check runs on it.
- Look before you show. `si01.py map --pictures` draws every sung line over the vocal stem, `si01.py board` draws the board as pictures with every missing or stale pick marked, and `si01.py check` writes a strip of every take it checks. Look at them yourself, then show the person.
- Name quantities in the provider's unit: images, seconds, characters. Never prices.

## Her ID block

Full, for close and medium shots:

```
{{id_full}}
```

Short, for full-length and wide shots:

```
{{id_short}}
```

When the katana is in the shot:

```
{{line_sword}}
```

When it is not, say so:

```
{{line_nosword}}
```

At the end of every prompt for a moving shot:

```
{{line_lock}}
```

The other lines (from behind, acting, singing, as a projection): `python3 scripts/si01.py character id`.

## The same in every frame

{{regulation}}

## What breaks her

{{breaks}}

## Her five rules

A story with her in it keeps these.

{{rules}}

## Sheets

{{sheets}}

Full-size copies of all of them in one zip: {{sheets_zip_url}}

## Where to look

| For | Read |
|---|---|
| Her whole file: outfits, looks, props, how she behaves | `references/character.md` |
| The shortest path to a whole film, a still, a shot or a singing shot | `references/make.md` |
| A whole film, stage by stage, from the song to the delivered file | `references/film.md` |
| The order of her story and the people around her | `references/universe.md` |
| What a person may do with what they make | `references/using.md` |
| The films, with links | `references/films.md` |
{{manual_rows}}

One film's story, numbers and production log: `python3 scripts/si01.py films SLUG --log`.

## The script

```
python3 scripts/si01.py id [--short]
python3 scripts/si01.py character [id|wears|drawn|regulation|breaks|rules|sheets]
python3 scripts/si01.py build still|shot|sung|sheet|edit|talk|voice|sfx|song [--scene ...] [--model FORM] ...   (build -h lists the rest)
python3 scripts/si01.py check FILE [--kind KIND]   (a prompt, or - to read one from stdin; or a still, take, cut, delivery file or sound)
python3 scripts/si01.py board [--open]   (board.html and board/board-N.jpg: every shot, its picture, words and marks)
python3 scripts/si01.py map --pictures   (song/map.html: every sung line over the vocal stem)
python3 scripts/si01.py find WORDS... ["a phrase"] [--her] [--film SLUG] [--kind still|shot|sheet|edit|lyrics|song-style|monologue] [--model NAME]
python3 scripts/si01.py prompt ID
python3 scripts/si01.py films [SLUG] [--log]
python3 scripts/si01.py manual [PAGE] [--section HEADING]
python3 scripts/si01.py sheets
```

The film commands are `have`, `key`, `hear`, `start`, `where`, `map`, `stems`, `slice`, `plan`, `shot`, `board`, `order`, `lock`, `make`, `hold`, `pick`, `cut`, `words`, `deliver`, `fix` and `studio`: `references/film.md` shows each in its place, and `python3 scripts/si01.py COMMAND -h` lists its options. `hear SONG --out FILE` writes the words faster-whisper hears in a song as a lyric sheet, for a song with no sheet. `stems` splits the vocal from the song with Demucs when it is installed, and `shot` sets a shot's fields on the board: `si01.py shot s03 kind=still scene="..."`. `pick SHOT FILE --crop x,y,w,h` or `--frame N` makes a shot's still from part of a picture or one frame of a take (-1 is the last). `order still --size large` asks for the biggest picture the tool makes, so a crop of it stays sharp (`--size WxH` names a size; on a paste card it is a setting to choose in the app). `order take --final-from DRAFT` orders the final of an approved draft, keeping its motion where the route can. `deliver --card-text TEXT` makes a plain end card from the person's words, `--teaser auto` finds the hook, `--vertical` with a teaser also makes the vertical teaser, `out/teaser-vertical.mp4`, and `--poster auto` picks a frame with no words on screen for the poster, from her shots first. `out/post.txt` is a draft for the people who watch: what in the video was generated, and with which tools.

Add `--json` for data. `python3 scripts/si01_mcp.py` serves her file, the prompts, the builder, the check, the films and the manual as MCP tools.

## Using her

People may make and share work with SI-01. What we ask of them is at {{using_url}} and in `references/using.md`: keep her on model, in character and dressed, no living person beside her, say what is generated, and release the work under their own name. The lyric sheets among the prompts are there to read, not to reuse.
