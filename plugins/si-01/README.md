# SI-01

SI-01's file for your agent: who she is, her reference sheets, the prompts her films ran, a builder that writes new prompts in the same form, the manual, and a kit that takes you from a song to a finished music video of her.

One plugin installs two things:

- the skill `si-01`, which your agent loads when you mention her. It carries her file, the film commands and a guide for every stage of a film;
- the MCP server `si-01`, which gives any agent her file as tools.

The scripts are MIT; SI-01, her sheets, the prompts and the lyrics are AgenC Studios' and follow https://si01.agenc.ag/using/ (see skills/si-01/LICENSE.txt).

## What you need

- **Python 3.10 or newer**, with no packages. Her file, the prompts and the builder need nothing else and no network.
- **ffmpeg**, to make a film: starting it, the song map, the cut, the words and delivery all run on it.
- **No GPU.** The models run where you already have them: in a web app, on a hosted service with your own key, or on your own ComfyUI.

One line each:

| System | Python | ffmpeg |
|---|---|---|
| Windows | `winget install Python.Python.3.13` | `winget install Gyan.FFmpeg` |
| macOS | `brew install python@3.13` | `brew install ffmpeg-full` |
| Linux | `sudo apt install python3` | `sudo apt install ffmpeg` |

On Windows, open a new terminal after installing, and run the scripts with `py` (the launcher python.org installs) or `python` in place of `python3`: there `python3` is often only the Microsoft Store's alias. The plugin starts its server with `python3`; if your agent says the si-01 server did not start, add it yourself with `py`, as in `claude mcp add si-01 -- py "C:\path\to\si01_mcp.py"` (`codex mcp add` takes the same), or write `python` for `python3` in the server's config.

On macOS, install `ffmpeg-full`: Homebrew's plain `ffmpeg` has no libass and no freetype, so it cannot draw the words. ffmpeg-full is keg-only, so it is not on PATH, and the kit finds it by itself. After installing Python from python.org on a Mac, run its Install Certificates.command once, before any call to a hosted model: without it every call fails its certificate check, and the kit stops at the first one and says so. `si01.py have` checks all of this and says what is missing.

## Install

Claude Code:

```
claude plugin marketplace add tetsuo-ai/si-01 --sparse .claude-plugin plugins
claude plugin install si-01@si-01
```

`--sparse` fetches only the kit, not the site's pictures.

To update it: `claude plugin marketplace update si-01`, then `claude plugin update si-01@si-01`, and start a new session. To remove it: `claude plugin uninstall si-01@si-01`, then `claude plugin marketplace remove si-01`.

Grok Build, then start a new Grok session (it fetches the whole repository, the site's pictures included, so the first add can take a while):

```
grok plugin marketplace add tetsuo-ai/si-01
grok plugin install si-01 --trust
```

To update it: `grok plugin marketplace update`, then `grok plugin update si-01`. To remove it: `grok plugin uninstall si-01`, then `grok plugin marketplace remove si-01`.

Codex, then start a new Codex session:

```
codex plugin marketplace add tetsuo-ai/si-01 --sparse .agents/plugins --sparse plugins
codex plugin add si-01@si-01
```

To update it: `codex plugin marketplace upgrade`, then `codex plugin add si-01@si-01` again. To remove it: `codex plugin remove si-01@si-01`, then `codex plugin marketplace remove si-01`.

Antigravity, from a clone of the repository (written from Antigravity's documents; we have not run these steps ourselves yet):

```
git clone https://github.com/tetsuo-ai/si-01
agy plugin install ./si-01/plugins/si-01
```

`agy plugin list` then shows it. In the Antigravity app or IDE, copy `si-01/plugins/si-01` into `~/.gemini/config/plugins/` for every workspace. After a Claude Code install, `agy plugin import claude` brings it over.

The Claude apps: download https://si01.agenc.ag/kit/si-01-skill.zip, click Plugins in the sidebar (or go to claude.ai/plugins), then Add and Upload skill (Upload plugin where the menu has no Upload skill), and choose the zip. Where the sidebar still shows Customize, it is Customize, Skills, the + button, Create skill, then Upload a skill. Code execution must be on: Code execution and file creation in Settings, Capabilities (Create and edit files in the newer layout). Then turn the skill on in your skills list, if it is off. In the Claude apps the skill gives her file, the builder, the films' prompts and the prompt check. A whole film, and the studio, need a computer with Python and ffmpeg, and we have not checked whether the apps' sandbox has ffmpeg: make a film in Claude Code, Codex or Grok Build on your own computer.

Any other agent that reads skills: unzip https://si01.agenc.ag/kit/si-01-skill.zip into its skills folder: `~/.agents/skills` for Codex and Antigravity (Antigravity also reads `~/.gemini/config/skills`), `~/.claude/skills` for Claude Code. unzip makes only one missing folder, so run `mkdir -p` on the folder first. Codex also reads the skill from a clone of the repository by itself, from its `.agents/skills` folder, when you start it inside the clone.

The server alone, for Codex: `codex mcp add si-01 -- python3 ~/.agents/skills/si-01/scripts/si01_mcp.py`, after the skill is unzipped there.

## Three ways to make a film

Ask in plain words:

```
Make a music video of SI-01 to this song. Here is the song and its lyric sheet.
```

The agent checks what your computer and you have, then walks the film with you a stage at a time: the vocal stem and the song map, the story, the look, the board, the stills, the takes, the cut, the words and the delivery (the master, a vertical, a teaser and a vertical teaser, a poster and your own end card). It shows you each stage and asks for your yes before anything is locked or sent to a model, and before each batch it shows you the exact requests it would send. Before the board is written, it says how many stills and takes the film asks for: a 3-minute song is about 60 shots. Every film lives in one folder, so you can stop at any stage and pick up later. What you need for each way:

- **Free apps only.** No key. For every still and shot the kit writes a paste card: you paste it into the app (ChatGPT, Dreamina, the Gemini app, Suno and others), and save each result in the film's `drop/` folder under the name on the card. The kit files it, and the cut, the words and the delivery run on your computer.
- **One key.** One Comfy key sends stills, moving shots, sung shots, voice lines and sound effects through Comfy Router, with nothing else to install. fal, Replicate, OpenRouter, ElevenLabs and the model makers' own keys work the same way for what each carries. You add a key once, in your own terminal (it reads the key with hidden typing, never from a pipe or an agent's shell), and the kit keeps it in your system's key store:

  ```
  python3 skills/si-01/scripts/si01.py key set COMFY_API_KEY
  ```

- **Your own ComfyUI.** With a Comfy key, the kit sends its own graphs to your ComfyUI, which runs the hosted partner nodes. It needs no GPU. Tell the kit where it is:

  ```
  python3 skills/si-01/scripts/si01.py have --comfyui http://127.0.0.1:8188
  ```

  The kit tries only the address you give, keeps it for the next run, and `--comfyui none` forgets it. When nothing answers there, `have` says so, and the kit sends to no other ComfyUI in its place.

Never paste a key into a chat or a file. The kit never prints, logs or stores a key anywhere but your system's key store.

## In your browser

If you would rather click than type, open the studio:

```
python3 skills/si-01/scripts/si01.py studio
```

With no film yet it opens a start page: what this computer has, the song, the lyric sheet, a title and Start, which makes the film folder and opens the film. With `--film my-film`, or inside a film's folder, it opens that film. The studio shows where the film is and the next step, the story and the lyric sheet with every sung word's time to fix by ear, the look, the board with every shot's picture (and part of a picture, or one frame of a take, cut for a shot), the paste cards with an upload box for each, your yeses (each shows what it covers first), and players for the cut and every delivered file, with the poster's next best frames. Every button runs the same command your agent would, and sending always shows the dry run first. It runs on this computer only, at an address with a token it prints, until you press Ctrl+C (on Windows, Ctrl+C in its window). Keys stay out of it: you set them with `si01.py key set`, in your own terminal.

## Use

Ask for one picture:

```
Make a still of SI-01 on a rooftop at dawn, close-up, in the hello, world look. Show me the prompt before you run it.
```

Or from a terminal, in a clone of https://github.com/tetsuo-ai/si-01 (paths start at its plugins/si-01 folder). After a plugin install the script sits in your agent's own plugin folder: ask your agent for the full command for si01.py on this computer, or copy any `next:` line the kit prints, which is always the whole command, with the script's full path.

```
python3 skills/si-01/scripts/si01.py id
python3 skills/si-01/scripts/si01.py build still --scene "She stands at the rail of a rooftop at dawn." --framing close
python3 skills/si-01/scripts/si01.py find rooftop --her --kind still
python3 skills/si-01/scripts/si01.py have
python3 skills/si-01/scripts/si01.py start "My Film" --song song.mp3
python3 skills/si-01/scripts/si01.py where --film my-film
python3 skills/si-01/scripts/si01.py studio --film my-film
```

The film commands are `have`, `key`, `hear`, `start`, `where`, `map`, `stems`, `slice`, `plan`, `shot`, `board`, `order`, `lock`, `make`, `hold`, `pick`, `cut`, `words`, `deliver`, `fix` and `studio`. `si01.py COMMAND -h` lists each one's options, and `where` ends with the next command.

## What you may do with her

Make, share and earn from work with her, and end it on your own card: no credit is needed. When you post, saying which AI you built it with and linking the kit helps the next person make one (the post text the kit writes ends on that line), and a mention of AgenC or TetsuoAI is appreciated. None of it is required. What we ask: https://si01.agenc.ag/using/

The site: https://si01.agenc.ag/
