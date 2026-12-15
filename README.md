# SI-01

SI-01 is the lead character of AgenC Studios' films. This repository is her file: the site, and the kit that gives an agent everything on it.

- **The site** (`site/`, built from `catalog/`): who she is, her films, her reference sheets, every prompt kept from each film, a prompt builder, and the manual.
- **The kit** (`plugins/si-01/`): one skill and one MCP server for Claude Code, Codex, Grok Build, Antigravity and any agent that reads skills. The skill carries her file and the film commands, which take a person from a song to a finished music video of her with whatever tools they have, in the chat with their agent or in the studio, a page in their browser.

## What you need

- **Python 3.10 or newer**, with no packages. Her file, the prompts and the builder need nothing else and no network.
- **ffmpeg**, to make a film: starting it, the song map, the cut, the words and delivery all run on it.
- **No GPU.** The models run where the person already has them: in a web app, on a hosted service with their own key, or on their own ComfyUI.

| System | Python | ffmpeg |
|---|---|---|
| Windows | `winget install Python.Python.3.13` | `winget install Gyan.FFmpeg` |
| macOS | `brew install python@3.13` | `brew install ffmpeg-full` |
| Linux | `sudo apt install python3` | `sudo apt install ffmpeg` |

On Windows, open a new terminal after installing, and run the scripts with `py` (the launcher python.org installs) or `python` in place of `python3`: there `python3` is often only the Microsoft Store's alias. The plugin's server is started with `python3` in every agent's config; if an agent says the si-01 server did not start, add it with `py`, as in `claude mcp add si-01 -- py "C:\path\to\si01_mcp.py"` (`codex mcp add` takes the same), or write `python` for `python3` in the server's config.

On macOS, install `ffmpeg-full`: Homebrew's plain `ffmpeg` formula has no libass and no freetype, so it cannot draw the words. ffmpeg-full is keg-only, so it is not on PATH, and the kit finds it by itself. After installing Python from python.org on a Mac, run its Install Certificates.command once, before any call to a hosted model: without it every call fails its certificate check, and the kit stops at the first one and says so. `si01.py have` checks all of this and says what is missing. The kit's Windows and macOS steps are written from each system's own documents: we have not run them on a Windows PC or a Mac yet.

## Install the kit

Claude Code:

```
claude plugin marketplace add tetsuo-ai/si-01 --sparse .claude-plugin plugins
claude plugin install si-01@si-01
```

`--sparse` fetches only the kit, not the site's pictures.

To update it: `claude plugin marketplace update si-01`, then `claude plugin update si-01@si-01`, and start a new session. To remove it: `claude plugin uninstall si-01@si-01`, then `claude plugin marketplace remove si-01`.

Grok Build, then a new Grok session (it fetches the whole repository, the site's pictures included, so the first add can take a while):

```
grok plugin marketplace add tetsuo-ai/si-01
grok plugin install si-01 --trust
```

To update it: `grok plugin marketplace update`, then `grok plugin update si-01`. To remove it: `grok plugin uninstall si-01`, then `grok plugin marketplace remove si-01`.

Codex, then a new Codex session:

```
codex plugin marketplace add tetsuo-ai/si-01 --sparse .agents/plugins --sparse plugins
codex plugin add si-01@si-01
```

To update it: `codex plugin marketplace upgrade`, then `codex plugin add si-01@si-01` again. To remove it: `codex plugin remove si-01@si-01`, then `codex plugin marketplace remove si-01`.

Antigravity, from a clone (written from Antigravity's documents; not yet run by us):

```
git clone https://github.com/tetsuo-ai/si-01
agy plugin install ./si-01/plugins/si-01
```

The Claude apps take the skill as a zip: download https://si01.agenc.ag/kit/si-01-skill.zip, click Plugins in the sidebar (or go to claude.ai/plugins), then Add and Upload skill (Upload plugin where the menu has no Upload skill), and choose it; where the sidebar still shows Customize, it is Customize, Skills, the + button, Create skill, then Upload a skill. Code execution must be on: Code execution and file creation in Settings, Capabilities (Create and edit files in the newer layout). Then turn the skill on in your skills list, if it is off. In the Claude apps the skill gives her file, the builder, the films' prompts and the prompt check. A whole film, and the studio, need a computer with Python and ffmpeg, and we have not checked whether the apps' sandbox has ffmpeg: make a film in Claude Code, Codex or Grok Build on the person's own computer. Any other agent that reads skills takes the same zip, unpacked into its skills folder: `~/.agents/skills` for Codex and Antigravity (Antigravity also reads `~/.gemini/config/skills`), `~/.claude/skills` for Claude Code. Codex also finds the skill by itself in a clone of this repository, in `.agents/skills/`, when you start Codex inside the clone.

Then ask for something:

```
Make a still of SI-01 on a rooftop at dawn, close-up, in the hello, world look. Show me the prompt before you run it.
```

```
Make a music video of SI-01 to this song. Here is the song and its lyric sheet.
```

## Three ways to make a film

The agent checks what the computer and the person have (`si01.py have`), then walks the film a stage at a time: the vocal stem and the song map, the story, the look, the board, the stills, the takes, the sung shots, the cut, the words and the delivery (the master, a vertical, a teaser and a vertical teaser, a poster, the person's own end card and a post text draft for viewers). It asks for the person's yes before anything is locked or sent to a model, shows the exact requests of each batch first (`si01.py make --dry-run`), and keeps every film in one folder, so it can stop at any stage and pick up later. Before the board is written, `si01.py plan` says how many stills and takes the film asks for, and by which way: a 3-minute song is about 60 shots. The skill's guide to the whole run is `references/film.md`.

- **Free apps only.** No key. For every still and shot the kit writes a paste card. The person pastes it into the app (ChatGPT, Dreamina, the Gemini app, Suno and others) and saves each result in the film's `drop/` folder under the name on the card. The cut, the words and the delivery run on their own computer.
- **One key.** One Comfy key sends stills, moving shots, sung shots, voice lines and sound effects through Comfy Router, with nothing else to install. fal, Replicate, OpenRouter, ElevenLabs and the model makers' own keys work the same way for what each carries. A key is typed once, in the person's own terminal, and kept in the system's key store: `si01.py key set COMFY_API_KEY`. It reads the key with hidden typing and refuses a pipe or an agent's shell.
- **Their own ComfyUI.** With a Comfy key, the kit sends its own graphs to the person's ComfyUI, which runs the hosted partner nodes, so it needs no GPU: `si01.py have --comfyui ADDRESS`. It tries only that address, keeps it for the next run, and `--comfyui none` forgets it.

A key is never pasted into a chat or a file, and the kit never prints, logs or stores one anywhere but the system's key store. The kit counts every batch in the provider's own units (images, seconds, characters), never in prices.

A person who would rather click than type opens the studio, `si01.py studio`: a page on their own computer, at an address with a token. With no film yet it opens a start page (what the computer has, the song, the lyric sheet, a title and Start). For a film it shows where the film is, the story and the sung words' times to fix by ear, the look, the board with every shot's picture and a crop or a take's frame cut for a shot, the paste cards with an upload box each, the yeses (each shows what it covers first) and players for every file the film makes. Every button runs the same command as the terminal, and sending always shows the dry run first. Its files are in `kit/src/studio/`.

## From a terminal

These run from a clone. After a plugin install, the same script is in your agent's plugin folder: `~/.claude/plugins/cache/si-01/si-01/VERSION/skills/si-01/scripts/si01.py` for Claude Code, `~/.codex/plugins/cache/si-01/si-01/VERSION/skills/si-01/scripts/si01.py` for Codex.

Her file:

```
python3 plugins/si-01/skills/si-01/scripts/si01.py id
python3 plugins/si-01/skills/si-01/scripts/si01.py build still --scene "She stands at the rail of a rooftop at dawn." --framing close
python3 plugins/si-01/skills/si-01/scripts/si01.py find rooftop --her --kind still
python3 plugins/si-01/skills/si-01/scripts/si01.py check my_prompt.txt
```

A film:

```
python3 plugins/si-01/skills/si-01/scripts/si01.py have
python3 plugins/si-01/skills/si-01/scripts/si01.py start "My Film" --song song.mp3
python3 plugins/si-01/skills/si-01/scripts/si01.py where --film my-film
python3 plugins/si-01/skills/si-01/scripts/si01.py studio --film my-film
```

`where` prints the state of every stage and the next command, and `studio` opens the same film in the browser. Every `next:` line in a terminal is the whole command, with `python3` (`py` on Windows) and the script's full path, so it pastes in any folder; `--json` keeps the short `si01.py` form. Where something comes first, such as installing faster-whisper or saving the lyric sheet, the `next:` line says it in words. The film commands are `have`, `key`, `hear`, `start`, `where`, `map`, `stems`, `slice`, `plan`, `shot`, `board`, `order`, `lock`, `make`, `hold`, `pick`, `cut`, `words`, `deliver`, `fix` and `studio`; `si01.py -h` lists every command, and `si01.py COMMAND -h` its options.

## How this repository is laid out

| Folder | What it is |
|---|---|
| `catalog/` | The source of everything public: `character.json`, one file per film, each film's prompts and production log, the manual, the pages, the pictures, and the tools a film can use (`tools.json`, `routes.json`). Edit here. |
| `build/` | The generator. Python 3, standard library only. |
| `kit/src/` | The kit's own code: `si01.py`, `si01_mcp.py`, `si01kit/` (the package that makes films), the studio's page in `studio/`, the stage guides in `guides/`, the fonts for the words, the offline tests, the skill's page, and the install file templates in `manifests/`. |
| `site/` | The built site. Not in the repository: `build.py` writes it. Do not edit it: every build rewrites it. |
| `plugins/si-01/` | The built plugin, committed so it installs straight from this repository: Claude Code's and Grok Build's files in `.claude-plugin/` and `.mcp.json`, the Agent Plugins files Codex reads (`plugin.json`, `mcp.json`), and Antigravity's (`.antigravity-plugin/`, `mcp_config.json`). |
| `.agents/` | Codex's marketplace and a copy of the skill for any agent that reads workspace skills; both built and committed. |

## Build

```
python3 build/build.py            # the site and the kit, with public addresses
python3 build/build.py --local    # the same, for a preview on 127.0.0.1:8801
python3 build/build.py --check    # build, then run the gates
```

Preview:

```
python3 build/build.py --local
cd site && python3 -m http.server 8801 --bind 127.0.0.1
```

The gates check that every film is complete, every link and picture resolves, nothing private is in any file, the counts agree on every surface, the site's prompt builder and the kit's give the same text, and the skill and the server answer from a clean folder.

The film commands have offline tests. They make their own media with ffmpeg and need no key and no network:

```
cd kit/src && python3 tests/run.py
```

## Putting it online

1. Set the addresses in `catalog/site.json`: `site_url` for the site, `repo_url` and `repo_slug` for this repository. Every install line on the site, in the skill and in the plugin is written from them.
2. `python3 build/build.py --check` and read the gates.
3. Put the `site/` folder on any static host. It has no server side.
4. Push this repository to the address in `repo_slug`. The plugin installs straight from it: `plugins/si-01/`, `.claude-plugin/marketplace.json` and `.agents/` are built files that are committed for that reason.

The MCP server also runs over HTTP for anyone who wants one address for many clients:

```
python3 plugins/si-01/skills/si-01/scripts/si01_mcp.py --http 8765
claude mcp add --scope user --transport http si-01 http://127.0.0.1:8765/mcp
```

Behind your own HTTPS proxy, start it with `--host 0.0.0.0`. It is read-only and keeps no state.

## Change something

- **Her words** (the ID block, an outfit, a rule): `catalog/character.json`. The page, the builder, the skill and the server all take them from there.
- **A film**: `catalog/films/SLUG.json`, `catalog/prompts/SLUG.json`, `catalog/records/SLUG.md`, and its pictures made with `build/media.py`. Add the slug to `catalog/films.json`. `python3 build/check_catalog.py SLUG` checks it.
- **A manual page**: `catalog/manual/NN-slug.md`.
- **The address the site will live at**: `site_url` in `catalog/site.json`.

## Using SI-01

What you may make with her and what we ask is on the site under Using SI-01, and in `catalog/pages/using.md`.

The code in this repository is under the MIT licence. SI-01, her pictures and the films are AgenC Studios' and are covered by Using SI-01.
