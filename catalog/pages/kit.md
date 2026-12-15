---
title: The kit
summary: One skill and one small server. They give an agent her file, the films' prompts and a builder that writes new prompts in her words, and the script takes a song to a finished film, from the chat or from a page in your browser.
---

## What is in it

- **The skill, `si-01`.** Her ID block and the rules that hold in every frame, where to look for everything else, and the whole manual as reference pages. An agent loads it when you mention her.
- **The script, `si01.py`.** The same file from a terminal: print her ID block, search the films' prompts, build a prompt, check one you wrote, list her sheets. It also makes a whole film from a song, below. Python 3.10 or newer and nothing else; the film commands also need ffmpeg.
- **The studio, `si01.py studio`.** The film in your browser, on your own computer: the next step, the story, the look, the board with every shot's picture, the paste cards with an upload box for each, your yeses, and a player for every file the film makes. Every button runs the same command as the terminal.
- **The server, `si01_mcp.py`.** The same again as tools any MCP client can call. One file, no dependencies, no network.
- **Four stage guides** for your agent, in the skill's references folder: film.md runs a whole film, tools.md covers your tools and keys, sound.md the song, its map, voices and sound effects, finish.md the cut, the checks and delivery.
- **Her reference sheets**, ready to attach to a prompt. The full-size files are in the [sheets zip](/kit/si-01-reference-sheets.zip).

Everything in the kit is built from the same files as this site, so the two cannot disagree.

## From a terminal

Where the script is depends on how you installed the kit. After the zip, it is `~/.claude/skills/si-01/scripts/si01.py` (or the same under `~/.agents/skills` for Codex). In a clone of the repository, it is `plugins/si-01/skills/si-01/scripts/si01.py`. After a plugin install, it sits in your agent's own plugin folder, for Claude Code `~/.claude/plugins/cache/si-01/si-01/VERSION/skills/si-01/scripts/si01.py`; or ask your agent for the full command for si01.py on this computer. After the zip:

```
python3 ~/.claude/skills/si-01/scripts/si01.py id
python3 ~/.claude/skills/si-01/scripts/si01.py find rooftop dawn --kind still
python3 ~/.claude/skills/si-01/scripts/si01.py build still --scene "She stands at the rail of a rooftop at dawn." --framing close
python3 ~/.claude/skills/si-01/scripts/si01.py check my_prompt.txt
```

On Windows, write `py` (the launcher python.org installs) or `python` in place of `python3`: there `python3` is often only the Microsoft Store's alias.

## Making a film

The script takes a song to a finished film in one folder, stage by stage. Each command says what it did and the one next command, and `si01.py where` gives the state of every stage at any time. In a terminal every `next:` line is the whole command, with the script's full path, so you can paste it in any folder. Where something comes first, such as installing faster-whisper or saving the lyric sheet, the `next:` line says it in words. `si01.py make` sends only the batches you have locked, and after `si01.py hold` it sends nothing at all. Below, `si01.py` stands for the script's full path.

| Stage | Command | What it does |
|---|---|---|
| What you have | `si01.py have` | Checks Python, ffmpeg, free disk, your keys by name and a ComfyUI address, and says what each one unlocks. A ComfyUI address you give with `--comfyui` is the only one it tries, and it is kept for the next run. |
| Keys | `si01.py key set NAME` | Puts a key in your computer's own key store, typed at a hidden prompt. Run it in your own terminal: it never reads a key from a pipe or an agent's shell. |
| The film folder | `si01.py start "TITLE" --song FILE` | Makes the folder, decodes the song once and copies her sheets in. Add `--lyrics FILE` if you have the words; without them the song map hears them. Run the rest inside it. |
| The studio | `si01.py studio` | Opens the film in your browser, at a local address with a token, until you press Ctrl+C. With no film yet, it opens a start page: what your computer has, the song, its lyric sheet, a title and Start. Every stage below runs from its buttons as well: every yes shows what it covers first, and sending shows the dry run first. It never reads or shows a key. |
| The vocal stem | `si01.py stems` | Splits the vocal from the song with Demucs on your computer, when it is installed, so the words are timed on the vocal and the sung shots are cut from it. Its first run downloads its model once. When it cannot split here, it says why, and the map hears the whole mix. |
| The song map | `si01.py map`, `si01.py map --pictures` | Beats, sections and the time of every sung word, with a word list to check by listening. `--pictures` draws every sung line over the vocal stem, so the times can be checked by eye. With no word source, every word of the lyric sheet goes in as a guess, to fix by ear, by eye or in the studio. |
| Story and look | `si01.py lock story`, `si01.py lock look` | Records your yes on the story page, and on the look once you have seen it in three test stills. |
| The board | `si01.py plan`, `si01.py shot SHOT FIELD=VALUE`, `si01.py board`, `si01.py lock board` | Exactly the slots you ask for, on the song's bars and clear of the sung lines where a bar allows, and how many stills and takes that asks for, by which way. Your agent writes each shot with `si01.py shot`, `si01.py board` lays every shot out as a page and as pictures, with every missing or stale pick marked, and you approve the board. |
| Sheets | `si01.py order sheet`, then lock, make and `si01.py pick ID FILE` | Sheets for every other person and place in the film, each picked by its person's or place's id. Hers come with the kit. |
| Stills | `si01.py order still`, `si01.py lock orders:still`, `si01.py make`, `si01.py pick SHOT FILE` | Orders in the form of the tool for your way in, your yes on the batch once `si01.py make --dry-run` has shown each request, the sending or the paste cards, then your pick for each shot. A paste card always shows its order as it is now. `si01.py make --wait SECONDS` keeps collecting for that long. `--size large` on the order asks for the biggest picture the tool makes, so a crop of it stays sharp. `--crop x,y,w,h` on a pick uses part of the picture, and `--frame N` one frame of a take; every pick says what the still check finds. |
| The board on the song | `si01.py cut --board` | Every still held on the song, to watch before any take is made. |
| Moving shots | `si01.py order take`, then lock, make and pick | A take from each picked still. `--quality draft` asks for the tool's quick draft to judge first, and `--final-from DRAFT` orders the final of the draft you approve, keeping its motion where the route can. `si01.py check` draws a strip of every take: five frames from its first to its last. |
| Sung and talking shots | `si01.py slice SHOT`, `si01.py order sung`, `si01.py order talk` | The audio for the shot, which the order also cuts when it is missing, then the take on it. A talking shot's line made apart from the song is cut with `si01.py slice SHOT --from FILE`. `si01.py check FILE` measures the take's lag against its slice and makes a strip of the mouth to look at. |
| Voice and effects | `si01.py order voice`, `si01.py order sfx`, then lock, make and `si01.py pick ID FILE` | Spoken lines and sound effects, when the film has them, each picked by its line's or cue's id. `si01.py order voice --design` designs the film's voice from its description, and `si01.py pick voice FILE` makes the preview you choose the film's voice. |
| The cut | `si01.py cut --review`, `si01.py lock picks`, `si01.py lock cut` | The frame-exact cut on the song, a copy with shot numbers to review, and your yes on the picks and on the cut. |
| The words | `si01.py words` | The sung words drawn on the cut from the song map. |
| Delivery | `si01.py deliver --vertical --teaser auto --poster auto` | The master, a 9:16 cut, a teaser around the song's hook and the same teaser at 9:16, a poster frame with no words on it (from her shots first), and a post text draft that tells viewers what in the video was generated, with which tools, and which AI you built it with. The sound effects go in at their times, and the loudness is read and written down, never changed. Add `--card FILE` to end the film on your own end card, or `--card-text "Made by NAME"` to have the kit set one from your words in both shapes. |
| A late fix | `si01.py fix SHOT FILE` | Replaces one shot in the master and proves every other frame unchanged, then names the deliver that makes again each short or poster that still shows the old shot. |

## Three ways to run it

None of them needs a GPU. Each needs Python 3.10 or newer and ffmpeg on your computer, where the cut, the words and the delivery run: on a Mac, Homebrew's `ffmpeg-full`, since its plain `ffmpeg` cannot draw the words. The Claude apps can hold the skill, but a film is made on your own computer. [The tools](/tools/) ranks the tools for each stage on each way, says how to connect each one and marks the routes we have not run.

The commands here carry the script's path after the zip. After a plugin install or in a clone, put [your own path](#from-a-terminal) in its place, or ask your agent to run them.

### Only free apps

You need an account in each app you use, and no key.

```
python3 ~/.claude/skills/si-01/scripts/si01.py have --apps chatgpt,dreamina,suno
```

Every order becomes a paste card: the app, each field to paste, the files to attach, the settings to choose and the name to save the result under. Each still's prompt also says the picture's shape, since an app reads the prompt. One page, orders/cards.html, holds every open card with a copy button for each field. Save what the app gives you in the film's drop/ folder under that name, or drop it on the card's upload box in the studio, and `si01.py make` files it with the film's other stills and takes. Suno makes the song, and its free-plan songs are personal and non-commercial. Most apps do not publish how far a free tier goes, and some free plans make every picture public, Ideogram's and Recraft's among them. A film is many cards: a 3-minute song at about 3 seconds a shot is about 60 shots, so about 60 stills and 60 takes, and `si01.py plan` says the count for your board before you begin. `si01.py plan --length 6` makes about half as many shots, and `--kind still` makes a film of held pictures with no takes.

### One key

You need one key: a Comfy key reaches the most.

```
python3 ~/.claude/skills/si-01/scripts/si01.py key set COMFY_API_KEY
python3 ~/.claude/skills/si-01/scripts/si01.py have
```

A Comfy key reaches Seedream 5.0 Pro, GPT Image, Seedance 2.5, Gemini Omni Flash, MiniMax H3 and ElevenLabs through Comfy Router, with no ComfyUI to install. A fal key, `FAL_KEY`, reaches H3 Max Lip Sync, which moves one picture to a whole vocal. The kit sends each locked order, writes the request down before it waits, and saves the results at once, since hosted results expire.

### Your own ComfyUI

You need ComfyUI, on a computer with no GPU if you like, and a Comfy key.

```
python3 ~/.claude/skills/si-01/scripts/si01.py key set COMFY_API_KEY
python3 ~/.claude/skills/si-01/scripts/si01.py have --comfyui ADDRESS
```

The kit sends graphs of Comfy's partner nodes to your ComfyUI with your key. Partner nodes run on Comfy's servers, so a ComfyUI with no GPU works. Unlike Comfy Router, it reaches H3 Max Lip Sync.

## What to ask an agent

```prompt
Find three stills from the films where SI-01 is seen from behind, and show me their prompts.
```

```prompt
Write a Seedance prompt for an 8 second shot: SI-01 walks down a long archive aisle toward a lit window. Check it against her file before you show me.
```

```prompt
I have a 2:40 song. Plan a music video with SI-01 the way the manual does it, and tell me what I must decide at each lock.
```

```prompt
Make a music video of SI-01 to my song, song.mp3, with its lyric sheet, lyrics.txt. Check this computer with `si01.py have`, use what it finds, and stop for my yes at every lock and before every batch.
```

```prompt
Open my film in the studio, so I can see the board and say yes there.
```

## Building it yourself

The kit and this site are built by one command from one folder of plain files. The source is at [{{repo_url}}]({{repo_url}}).

```
python3 build/build.py --check
```
