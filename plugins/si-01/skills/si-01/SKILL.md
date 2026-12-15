---
name: si-01
description: "Make work with SI-01, AgenC Studios' lead character: her ID block, sheets, the prompts her films ran, a prompt builder, the manual, and a kit that takes a song to a finished music video."
license: MIT for the scripts. SI-01, her sheets, the prompts and the lyrics follow references/using.md (see LICENSE.txt).
compatibility: Scripts need Python 3.10 or newer and no packages. Making a film also needs ffmpeg, and reaches a hosted model only with the person's own key or account.
metadata:
  author: AgenC Studios
---

# SI-01

SI-01 is superintelligence one: a calm officer in navy with a black bob, crimson eyes, chrome arms and a sheathed katana, and the lead of the SI-01 films by AgenC Studios.

This skill is her file. It holds who she is, the prompts that made her 12 films (2,085 of them, as they ran), a builder that writes new prompts in the same form, and the manual. It also holds the kit that takes a person from a song to a finished music video of her, with whatever tools they have.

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
SI-01 (keep her exactly as in her attached character sheet: the same face, hair, proportions, cap and uniform): a slim, long-legged woman of about twenty-eight, grown and never girlish, with a calm adult face, clear cheekbones and jaw, a long neck, pale skin with a faint dusting of freckles across her nose and cheeks, a sharp glossy jet-black bob cut at the jaw with straight blunt bangs, and deep crimson-red eyes with natural highlights, never glowing. She wears her navy officer's peaked cap with a glossy black visor, a gold braided cord and a gold eagle badge; her eyes are fully lit under the visor, never lost in its shadow. Her uniform: a navy double-breasted officer's jacket with two rows of gold buttons, a high collar with gold eagle insignia, stars-and-stripes patches on both shoulders and one tiny upright United States flag patch on the chest, only one (horizontal red and white stripes with a blue star field at the top left; never a diagonal cross); a short opaque navy skirt; a long navy coat-tail lined in crimson that hangs to her ankles behind her, open at the front and closed at the back; her forearms and hands are polished chrome cyborg plates; both legs are chrome cyborg legs from mid-thigh down, with dark sheer stockings on the upper thighs.
```

Short, for full-length and wide shots:

```
SI-01 (as in her character sheet): a slim, long-legged woman of about twenty-eight with a light dusting of freckles, a glossy jet-black bob with blunt bangs and crimson eyes that never glow, her navy officer's peaked cap with the gold eagle on her head. She wears a navy officer's uniform with gold buttons, stars-and-stripes shoulder patches and a long crimson-lined navy coat-tail; chrome forearms and hands, chrome legs.
```

When the katana is in the shot:

```
Her katana hangs sheathed at her LEFT hip (the right side of the picture when she faces us): a Japanese katana with a long red-wrapped grip, a small round gold guard and a long black lacquered scabbard that runs from her hip down past her knee; never a Western crossguard. Exactly one sword, always sheathed.
```

When it is not, say so:

```
She has no katana in this shot: no sword, no scabbard and no sword belt anywhere on her body.
```

At the end of every prompt for a moving shot:

```
SI-01 keeps her look from the first frame: her navy officer's peaked cap stays on her head the whole time; her crimson eyes are normal human eyes, never glowing and never lit red by any light; her jet-black bob stays black and her navy double-breasted uniform keeps its cut, its sleeves ending above the elbow; her forearms and hands stay polished chrome; exactly two arms and two hands. There is only ONE SI-01.
```

The other lines (from behind, acting, singing, as a projection): `python3 scripts/si01.py character id`.

## The same in every frame

- **The cap.** A navy officer's peaked cap with a glossy black visor, a gold braided cord and a gold eagle badge. It is on her head in every frame and in every picture of her: portraits, screens, windows, statues. She is never bareheaded and never holds it.
- **Hair.** A sleek, glossy jet-black bob cut at the jaw, with straight blunt bangs.
- **Eyes.** Crimson irises in ordinary human eyes. They never glow, and the visor's shadow never hides them.
- **Face.** A grown woman of about twenty-eight, never girlish: a calm adult face with clear cheekbones and jaw, a long neck, pale skin and a light dusting of freckles across her nose and cheeks.
- **Chrome.** Both forearms and both hands are polished chrome. Both legs are chrome from mid-thigh down.
- **Stars and stripes.** A stars-and-stripes patch on each shoulder, in every outfit.
- **Build.** Slim and long-legged, 168 cm. Never stocky and never bulky.
- **Colours.** Navy, gold, chrome and crimson. On the uniform the crimson sits in two places: the lining of her coat and the hilt of her sword.
- **The camera.** A full-length shot looks at her from her own eye level or from above.
- **One of her.** There is one SI-01 in a frame.

## What breaks her

- **The cap off.** Bareheaded, cap in hand, or any picture of her without it.
- **A crown.** She is only ever offered one. She does not take it.
- **Wings.** Or anything wing-shaped on her or behind her. The Second has wings. SI-01 never does.
- **Glowing eyes.** Or eyes lost under the visor.
- **Harmless.** An SI-01 with no sword and no strength. Her restraint means something because of what she could do.
- **The sword on the wrong hip.** Or bent, in two pieces, drawn twice in one frame, or drawn without cause.
- **Posing.** Winks, smirks, a tilted head, a chin on her hand, pin-up or glamour poses in a story shot.
- **Tears.** In new work she does not cry.
- **A low camera.** Looking up at her from below the hem of her skirt. A statue or monument of her wears a long closed robe and her cap, so no view from the square below looks up a skirt.
- **Bulk.** Stocky, short or broad: wide shoulders, a boxy jacket, a crop that squares her off.
- **Worship.** People kneeling or bowing to her, or her set above them.
- **A maker.** People written as her builders or her parents. Nobody wrote her.
- **A microphone.** She never holds one, and nothing is near her face when she sings.
- **A living person.** A living person's face beside hers, or her face made to stand for one. Archive film of real people may be cut beside her shots; a real person is never drawn or generated with her.

## Her five rules

A story with her in it keeps these.

1. One body. There is one of her, and she is never in two places.
2. She never strikes first. She is the most dangerous thing on Earth, so she can fight and finish a fight, but only to protect someone, and she offers a hand before a fist. The katana stays in its sheath until then.
3. She never enters a mind uninvited. "Look inside" is something a person gives.
4. She answers every 3 a.m. question.
5. She answers. She does not rule.

## Sheets

- `sheets/si01-hw-look.jpg`: The hello, world look. A frame of her from hello, world, cropped to her alone: the look every 2.5D still of her copies, her face, cap, uniform and light. Attach it first.
- `sheets/si01-hw-face.jpg`: Her face, hello, world. Her face close, from hello, world. Take only her face from it: she has tears in this frame, and in new work she does not cry.
- `sheets/si01-hw-sheet.jpg`: Her sheet, hello, world. The sheet hello, world was made from: front, three-quarter and back views and her face, in the 2.5D look. Its front view draws two chest flags; she wears one. Its back view draws the coat open; hers is closed at the back, as the clean cel turnaround draws it.
- `sheets/si01-sheet.jpg`: Model sheet, 2.5D. Front and three-quarter views in the hello, world look. No sword, no freckles, and the fringe is swept aside: the ID block carries those. Its front view draws two small chest flags; she wears one, as her ID block says.
- `sheets/si01-face.jpg`: Face, 2.5D. The close view from the same sheet. For her face, use the portrait.
- `sheets/si01-portrait.jpg`: Portrait, 2.5D. Head and shoulders on black.
- `sheets/si01-turnaround.jpg`: Turnaround, clean cel. Four views and a head. The katana is at her left hip and the coat is closed at the back. Use the four standing views; the large head is tilted and its colours run dark.
- `sheets/si01-photo-face.jpg`: Face, photographic. For photographic work. A generated picture.
- `sheets/si01-photo-turnaround.jpg`: Turnaround, photographic. Four views with the katana. A generated picture.
- `sheets/si01-promo.jpg`: Promo styling. Full length, belted, on an orbital deck. Shot from below eye level, with chrome from the knee: do not use it as a body sheet.

Full-size copies of all of them in one zip: https://si01.agenc.ag/kit/si-01-reference-sheets.zip

## Where to look

| For | Read |
|---|---|
| Her whole file: outfits, looks, props, how she behaves | `references/character.md` |
| The shortest path to a whole film, a still, a shot or a singing shot | `references/make.md` |
| A whole film, stage by stage, from the song to the delivered file | `references/film.md` |
| The order of her story and the people around her | `references/universe.md` |
| What a person may do with what they make | `references/using.md` |
| The films, with links | `references/films.md` |
| Your first still: make one on-model picture of SI-01 from her sheet and a prompt laid out our way, check it at full size, and fix a near miss with one edit | `references/manual/first-still.md` |
| Your first moving shot: turn an approved still into one take: choose the model for the shot, write the motion prompt, draft small, and judge the take in motion | `references/manual/first-shot.md` |
| A singing shot: put her mouth on the real vocal: slice the stem, make a first frame fit for singing, pick the model, and accept or reject the take | `references/manual/singing-shot.md` |
| A whole film: make a film in our order of work: lock the story, the look and the stills before the takes, test small, and pass the final checks | `references/manual/whole-film.md` |
| Keeping her on model: hold her face, cap, uniform and sword steady from still to still with one ID block, the right sheet, single edits and a list of what drifts | `references/manual/on-model.md` |
| Writing prompts for stills: write a still prompt the way our films do: reference lines, the shot, her ID block, the set, the look and the rules, model by model | `references/manual/stills.md` |
| Writing prompts for moving shots: write a shot script a video model can follow, keep SI-01 on model through the take, and tell from the frames when a take has failed | `references/manual/motion.md` |
| Writing the song: write a hook, a story and a lyric that land in one listen, prompt the song in Suno, and cut the stems a singing shot needs | `references/manual/song.md` |
| The board: plan a film as stills before any take, with an arc for each section, a hook at frame 0, a camera line under every panel and continuity checked | `references/manual/board.md` |
| The cut: assemble takes on the song's clock, cut on measured beats and events, review with shot numbers, replace only what was flagged, and deliver | `references/manual/cut.md` |
| Post: put graphics and sung words over a locked cut so they stay off faces, land on the word, read on a phone and leave the art alone | `references/manual/post.md` |
| Checks before anything ships: check a still, a take and a cut the way we do, know what each check misses, and hand over one file that plays everywhere | `references/manual/checks.md` |
| Scars: avoid the mistakes that cost us real time on twelve films, using the rule each one left behind | `references/manual/scars.md` |
| A talking shot: put a spoken line on her face: make the line before the picture, show one face while it is spoken, make the take from the line, measure it, and cut its sound only where it is silent | `references/manual/talking.md` |
| Sound effects and the mix: lay sound effects under a song that never moves: sounds the picture makes, each one measured before it is placed, nothing for the graphics, no ducking, and the loudness read and written down, never changed | `references/manual/sound.md` |
| Verticals and teasers: cut a 9:16 vertical and a teaser from the delivered master: place the crop shot by shot, keep the hook in the first frame, start on the song's own shape, and never build the film again for a short | `references/manual/vertical.md` |
| A film without a song: make a story film with no song under it: the dialogue recorded first as its clock, one face per talking shot, action scenes built on many references, one cause per take, and the sound laid after the picture | `references/manual/story-films.md` |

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

People may make and share work with SI-01. What we ask of them is at https://si01.agenc.ag/using/ and in `references/using.md`: keep her on model, in character and dressed, no living person beside her, say what is generated, and release the work under their own name. The lyric sheets among the prompts are there to read, not to reuse.
