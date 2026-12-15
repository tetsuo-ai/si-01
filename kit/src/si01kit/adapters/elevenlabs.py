"""ElevenLabs, direct: spoken lines, dialogue, voice design, sound effects, music and word timing.

The route "elevenlabs" (key ELEVENLABS_API_KEY, sent as the xi-api-key header). What each order becomes:

  voice   a spoken line in a chosen voice: POST /v1/text-to-speech/{voice}/with-timestamps on eleven_v4, so the
          audio comes back with the time of every character and the line's words are timed for a talking shot
  voice   mode "dialogue": several voices in one take, POST /v1/text-to-dialogue/with-timestamps on eleven_v4
  voice   mode "voice-design": a voice from a description, POST /v1/text-to-voice/design on eleven_ttv_v3; three
          previews come back, and keep_voice() adds the one the person picks to their own voices (never shared)
  voice   the film's designed voice (si01.py pick voice FILE) is kept once, before its first line is spoken:
          POST /v1/text-to-voice, then film.json voice.id takes the kept voice id and notes.md says so
  sfx     a sound effect: POST /v1/sound-generation on eleven_text_to_sound_v3, 0.5 to 30 seconds
  song    a song: POST /v1/music/detailed on music_v2_5, with the time of every sung word
  map     known words timed against a recording: POST /v1/forced-alignment (align() does it directly)

Every request names its model, since each endpoint's default is an older one. ElevenLabs answers within the request,
so send() makes the call, keeps the result in the film's orders/landed/ (the audio, plus a small JSON with its
timing, the preview voice ids, and how each file ends), and poll() hands it back to make.py. The key goes only into
the request header; preview() shows it as ****.

From ElevenLabs' docs (read 2026-11-27) and our own films: one audio tag at the start of a sentence, never inside
one (v4 then repeated the line or read the tag aloud); v4 has no SSML breaks, and Style and Speed do not apply to it;
a designed voice works on v4, but ElevenLabs says it may act less well there than on earlier models; listen to the
last 50 ms of every file.
"""

from __future__ import annotations

import base64
import json
import math
import re
import struct
import urllib.parse
import uuid
from pathlib import Path

from .. import film, keys, media
from ..out import Problem, r3, read_json
from . import Unanswered, multipart, request
from .rest import amend, attachments, film_data, header, land, landed, model_of, shorten

KEY = "ELEVENLABS_API_KEY"
TESTED: list = ["elevenlabs"]  # word timing ran for real; LIVE says which parts did
LIVE: dict = {     # each part run for real (2026-11-27): what ran and what came back
    "align": {"ok": True, "ran": "30 s of a sung vocal stem with its 100 sheet words, twice: align() timed 100 of 100, "
              "starts a median 72 ms (90th percentile 178 ms) from the song map's own word starts; song.py's map "
              "--from elevenlabs matched 100 of 100, median 68.5 ms (90th percentile 167 ms)."},
    "design": {"ok": False, "ran": "refused before any audio: HTTP 401 quota_exceeded (the account was out of credits)"},
    "speech": {"ok": False, "ran": "refused before any audio: HTTP 401 quota_exceeded (the account was out of credits)"},
    "sfx": {"ok": False, "ran": "refused before any audio: HTTP 401 quota_exceeded (the account was out of credits)"},
    "keep": {"ok": False, "ran": "never run for real: it needs a designed voice, and voice design was refused (the "
             "account was out of credits); tested offline only"},
}
BASE = "https://api.elevenlabs.io"
KEEP_URL = f"{BASE}/v1/text-to-voice"   # keeps a designed voice in the person's own voices
KEPT_PLACEHOLDER = "KEPT_VOICE_ID"    # a dry run's speech address before the film's designed voice is kept
MODELS = {"speech": "eleven_v4", "dialogue": "eleven_v4", "design": "eleven_ttv_v3",
          "sfx": "eleven_text_to_sound_v3", "music": "music_v2_5", "align": "forced-alignment"}
FORMAT = "mp3_44100_128"     # every plan; 192 kbps MP3 needs Creator or above, 44.1 kHz PCM and WAV need Pro or above
SPEECH_CHARS = 100_000       # eleven_v4, per request
DIALOGUE_CHARS = 2_000       # all inputs together, for reliable generation
DIALOGUE_VOICES = 10
DESIGN_TEXT = (100, 1000)    # the sample a designed voice speaks
SFX_SECONDS = (0.5, 30.0)    # the API reference (the overview page says 0.1 to 30)
MUSIC_MS = (3_000, 600_000)
DOCS = ["https://elevenlabs.io/docs/overview/models.md",
        "https://elevenlabs.io/docs/overview/capabilities/text-to-speech/best-practices.md",
        "https://elevenlabs.io/docs/api-reference/text-to-speech/convert-with-timestamps.md",
        "https://elevenlabs.io/docs/api-reference/text-to-dialogue/convert-with-timestamps.md",
        "https://elevenlabs.io/docs/api-reference/text-to-voice/design.md",
        "https://elevenlabs.io/docs/api-reference/text-to-voice/create.md",
        "https://elevenlabs.io/docs/api-reference/text-to-sound-effects/convert.md",
        "https://elevenlabs.io/docs/api-reference/music/compose-detailed.md",
        "https://elevenlabs.io/docs/api-reference/forced-alignment/create.md"]
WHAT = {"speech": "a spoken line", "dialogue": "a dialogue", "design": "a voice design", "sfx": "a sound effect",
        "music": "a song", "align": "word timing"}
_TAG = re.compile(r"\[[^\[\]]{1,200}\]")


# ------------------------------------------------------------------ what the order asks for

def kind_of(order: dict) -> str:
    """speech, dialogue, design, sfx, music or align."""
    f = order.get("fields") or {}
    mode = str(order.get("mode") or f.get("mode") or "").strip().lower()
    form = str(order.get("form") or f.get("model") or "").strip().lower()  # the builder form: elevenlabs-v4, voice-design
    model = str(order.get("model") or f.get("model_id") or "").lower()
    stage = str(order.get("stage") or "").lower()
    if stage == "map" or mode in ("align", "forced-alignment") or model == "forced-alignment":
        return "align"
    if stage == "sfx" or model.startswith("eleven_text_to_sound"):
        return "sfx"
    if stage == "song" or model.startswith("music_"):
        return "music"
    if stage in ("voice", "talk"):
        if mode in ("voice-design", "design") or form == "voice-design" or "ttv" in model:
            return "design"
        if mode == "dialogue" or form == "dialogue" or f.get("inputs") or f.get("voices"):
            return "dialogue"
        return "speech"
    raise Problem(f"ElevenLabs makes voice lines, sound effects, songs and word timing; the order "
                  f"{order.get('id', '')} is a {stage or 'blank'} order.")


FITS = {"speech": lambda m: m.startswith("eleven_") and "ttv" not in m and "sound" not in m,
        "dialogue": lambda m: m.startswith("eleven_") and "ttv" not in m and "sound" not in m,
        "design": lambda m: "ttv" in m, "sfx": lambda m: m.startswith("eleven_text_to_sound"),
        "music": lambda m: m.startswith("music_"), "align": lambda m: False}


def model_for(order: dict, kind: str) -> str:
    """The order's own model id (or its tool's) when it fits the kind, else the newest for the kind."""
    own = model_of(order, "elevenlabs")
    return own if own and FITS[kind](own) else MODELS[kind]


def tag_notes(text: str) -> list:
    """Audio tags that are not at the start of a sentence: in our films v4 then repeated the line (up to 8 times)
    or read the tag aloud."""
    notes = []
    for m in _TAG.finditer(text):
        before = text[: m.start()].rstrip()
        while before.endswith("]"):  # several tags in a row at a sentence start count as one
            k = before.rfind("[")
            if k < 0:
                break
            before = before[:k].rstrip()
        if before and not before.endswith((".", "!", "?", "\u2026", ":", "\n", '"', "\u201d")):
            notes.append(f"The tag {m.group(0)} sits inside a sentence. In our films that made v4 repeat the line or "
                         "read the tag aloud: put each tag at the start of a sentence.")
    if text.count("...") + text.count("\u2026") > 2:
        notes.append("Many ellipses: in our films they also made v4 repeat a line. Use few.")
    return notes


def spoken(text: str) -> str:
    """The words without their audio tags."""
    return " ".join(_TAG.sub(" ", text).split())


def voice_of(order: dict, folder, keep: bool = False) -> str:
    """The voice id: the order's fields (voice_id or voice), else film.json's "voice": {"id": "ID"} (the film's
    voice, as order.py reads it), else the cast member's entry ("voice": "ID" or {"elevenlabs": "ID"}, or
    "voice_id").

    A film's voice picked from a voice design preview (si01.py pick voice FILE) starts as the preview's generated voice
    id: film.json voice.id and voice.generated are the same id, and the voice is not in the person's own voices yet.
    With keep, which send() passes before a line is spoken, keep_voice() keeps it there once, the kept voice id goes
    into film.json voice.id at once (voice.generated stays as it was) and notes.md says so. An order written before
    that, which still names the generated id, is spoken in the kept voice. Without keep (a dry run) nothing is sent
    and the generated id comes back."""
    return _voice(order, folder, keep)["id"]


def _designed(data: dict) -> tuple:
    """(film.json voice.id, voice.generated), each "" when it is not set."""
    voice = data.get("voice") if isinstance(data.get("voice"), dict) else {}
    return tuple(voice[k].strip() if isinstance(voice.get(k), str) else "" for k in ("id", "generated"))


def _voice(order: dict, folder, keep: bool = False) -> dict:
    """voice_of() with what a request needs besides the id: {"id", "note": a sentence about the film's designed voice,
    or "", "keep": the keeping call still to make before a line ({} when none), "kept": what this call kept ({} when
    it kept nothing)}."""
    out = {"id": "", "note": "", "keep": {}, "kept": {}}
    f = order.get("fields") or {}
    named = next((v.strip() for v in (f.get("voice_id"), f.get("voice"), order.get("voice_id"))
                  if isinstance(v, str) and v.strip()), "")
    data = film_data(folder)
    top = data.get("voice")
    top = top.get("id") if isinstance(top, dict) else top
    chosen = named or (top.strip() if isinstance(top, str) else "")
    vid, gen = _designed(data)
    if gen and chosen == gen and vid and vid != gen:  # the film's designed voice, kept already: voice.id holds it
        note = (f"The order names the film's designed voice by its generated voice id, {gen}; that voice was kept as "
                f"{vid} (film.json voice.id), so the line is spoken in it.") if named else ""
        return dict(out, id=vid, note=note)
    if gen and chosen == gen == vid:  # the film's designed voice, never kept
        name, desc = _keep_parts(folder, data)
        if keep:
            return dict(out, **_keep_film_voice(folder, gen, name, desc))
        note = (f"Before this line, make keeps the film's designed voice (generated voice id {gen}) in the person's "
                f"own ElevenLabs voices once, as \"{name}\", writes its kept voice id into film.json voice.id and "
                "speaks the line in it.")
        if not desc:
            note += " Keeping it needs the description it was designed from: write it into film.json voice.describe."
        return dict(out, id=gen, note=note, keep={"generated": gen, "name": name, "description": desc})
    if chosen:
        return dict(out, id=chosen)
    want = order.get("cast") or []
    if not want and order.get("shot"):
        want = next((s.get("cast") or [] for s in data.get("shots") or [] if s.get("id") == order.get("shot")), [])
    want = want or ["si01"]
    for c in data.get("cast") or []:
        if c.get("id") not in want:
            continue
        v = c.get("voice_id") or c.get("voice")
        if isinstance(v, dict):
            v = v.get("elevenlabs")
        if isinstance(v, str) and v.strip():
            return dict(out, id=v.strip())
    return out


def _keep_parts(folder, data: dict) -> tuple:
    """(the name, the description) the film's designed voice is kept under: film.json voice.name, else SI-01 with the
    film's title; voice.describe, else the description its voice design order was written from (the picked preview's
    sidecar names that order)."""
    voice = data.get("voice") if isinstance(data.get("voice"), dict) else {}
    title = " ".join(str(data.get("title") or "").split())
    name = " ".join(str(voice.get("name") or "").split()) or (f"SI-01 ({title})" if title else "SI-01")
    desc = " ".join(str(voice.get("describe") or "").split())
    preview = str(voice.get("preview") or "").strip()
    if not desc and preview:
        try:
            side = read_json((Path(folder) / preview).with_suffix(".json"))
            desc = " ".join(_design_parts(read_json(Path(folder) / "orders" / f"{side['order']}.json"))[0].split())
        except (Problem, OSError, KeyError, TypeError, AttributeError, ValueError):
            desc = ""
    return name, desc


def _keep_film_voice(folder, gen: str, name: str, desc: str) -> dict:
    """Keep the film's designed voice in the person's own ElevenLabs voices, once, and write the kept voice id into
    film.json voice.id at once, so no later line and no rerun keeps it again. Returns _voice()'s fields."""
    if not desc:
        raise Problem(f"The film's voice is a designed voice that is not kept in your own ElevenLabs voices yet "
                      f"(generated voice id {gen}), and keeping it needs the description it was designed from. Write "
                      "that description into film.json voice.describe, then run make again. Nothing was sent.")
    try:
        kept = keep_voice(gen, name, desc)
    except Unanswered as exc:  # no line went out, so the take is not in doubt: say what to check, and make sends again
        raise Problem(f"Keeping the film's designed voice (generated voice id {gen}) got no whole answer from "
                      f"ElevenLabs, so no line was spoken. Look in your ElevenLabs voices for \"{name}\": if it is "
                      "there, write its voice id into film.json voice.id, then run make again; if not, just run make "
                      f"again. ({exc})")
    except Problem as exc:
        raise Problem(f"The film's designed voice (generated voice id {gen}) could not be kept in your own ElevenLabs "
                      f"voices, so no line was spoken. {exc}")
    try:
        data = film.load(folder)
        voice = dict(data["voice"]) if isinstance(data.get("voice"), dict) else {}
        voice.update(id=kept, generated=str(voice.get("generated") or gen))
        data["voice"] = voice
        film.save(folder, data)
    except (Problem, OSError, AttributeError) as exc:
        raise Problem(f"ElevenLabs kept the film's designed voice as {kept}, but film.json could not take its id "
                      f"({exc}). Write \"id\": \"{kept}\" into film.json voice by hand before the next make, or make "
                      "keeps the voice a second time. No line was spoken.")
    note = (f"Kept the film's designed voice (generated voice id {gen}) in the person's own ElevenLabs voices as "
            f"\"{name}\", once: its voice id, {kept}, is now film.json voice.id, and every line in the film's voice "
            "is spoken in it.")
    try:
        film.log(folder, note)
    except Exception:  # noqa: BLE001 - the log is a record only; film.json already holds the kept id
        pass
    return {"id": kept, "note": note, "kept": {"id": kept, "generated": gen, "name": name}}


def _no_voice() -> Problem:
    return Problem("ElevenLabs speaks a line in a voice you choose, and this order names none. Set film.json "
                   "\"voice\": {\"id\": \"VOICE_ID\"} (or the line's own \"voice\") and write the order again, or put "
                   "\"voice_id\" in the order's fields. A voice comes from your voices or the Voice Library (library "
                   "voices work without adding them). The kit ships no voice of hers: to make one, run si01.py order voice "
                   "--design, then si01.py pick voice FILE with the preview the person likes; the kit keeps it in "
                   "their voices before the first line.")


def _design_parts(order: dict) -> tuple:
    f = order.get("fields") or {}
    prompt = str(order.get("prompt") or "")
    desc = str(f.get("describe") or f.get("description") or "").strip()
    sample = str(f.get("sample") or f.get("text") or "").strip()
    if "Sample text:" in prompt:
        head, tail = prompt.split("Sample text:", 1)
        desc = desc or head.strip()
        sample = sample or tail.strip()
    desc = desc or prompt.strip()
    sample = sample or str(f.get("line") or "").strip()
    return desc, spoken(sample) if sample else ""


def _fit(text: str, lo: int, hi: int) -> str:
    """A sample of lo to hi characters: cut at the last sentence end that fits."""
    if len(text) <= hi:
        return text
    cut = text[:hi]
    ends = [m.end() for m in re.finditer(r"[.!?\u2026](\s|$)", cut)]
    return cut[: ends[-1]].strip() if ends and ends[-1] >= lo else cut.rsplit(" ", 1)[0]


def _dialogue_inputs(order: dict) -> list:
    """fields.inputs ([{text, voice_id}]) as given, or the prompt's NAME: text lines with fields.voices {NAME: id}."""
    f = order.get("fields") or {}
    if isinstance(f.get("inputs"), list):
        rows = [{"text": str(r.get("text") or "").strip(), "voice_id": str(r.get("voice_id") or "").strip()}
                for r in f["inputs"] if isinstance(r, dict)]
    else:
        voices = {str(k).strip().lower(): str(v).strip() for k, v in (f.get("voices") or {}).items()}
        rows = []
        for line in str(order.get("prompt") or "").splitlines():
            m = re.match(r"^\s*([^:\[\]]{1,40}):\s*(.+)$", line)
            if m:
                rows.append({"text": m.group(2).strip(), "voice_id": voices.get(m.group(1).strip().lower(), ""),
                             "who": m.group(1).strip()})
    if not rows:
        raise Problem("A dialogue needs its lines: fields.inputs as [{\"text\", \"voice_id\"}], or the prompt written "
                      "as NAME: line, one per line, with fields.voices {\"NAME\": \"voice id\"}.")
    missing = sorted({r.get("who", "?") for r in rows if not r["voice_id"]})
    if missing:
        raise Problem(f"No voice for {', '.join(missing)}: add them to fields.voices as {{\"NAME\": \"voice id\"}}.")
    if len({r["voice_id"] for r in rows}) > DIALOGUE_VOICES:
        raise Problem(f"A dialogue takes at most {DIALOGUE_VOICES} voices.")
    if sum(len(r["text"]) for r in rows) > DIALOGUE_CHARS:
        raise Problem(f"A dialogue request holds at most about {DIALOGUE_CHARS:,} characters; split the scene.")
    return [{"text": r["text"], "voice_id": r["voice_id"]} for r in rows]


def _settings(f: dict, dialogue: bool = False) -> dict:
    vs = {}
    if f.get("stability") is not None:
        vs["stability"] = float(f["stability"])
    if f.get("similarity") is not None:
        vs["similarity" if dialogue else "similarity_boost"] = float(f["similarity"])
    return vs


def _audio_in(order: dict, folder) -> Path:
    for a in attachments(order, folder):
        if a["kind"] in ("audio", "video") and a["path"]:
            return a["path"]
    f = order.get("fields") or {}
    if f.get("audio"):
        p = Path(f["audio"])
        p = p if p.is_absolute() else Path(folder) / p
        if p.is_file():
            return p
    raise Problem("Word timing needs the recording: attach the audio file to the order.")


def request_for(order: dict, folder, need_voice: bool = True, keep: bool = False) -> dict:
    """The request for an order, with no key in it: kind, model, url, json or form and files, timeout, notes. With
    keep (send() only), a spoken line in the film's designed voice keeps that voice first, once (voice_of)."""
    kind = kind_of(order)
    f = order.get("fields") or {}
    fmt = str(f.get("output_format") or FORMAT)
    model = model_for(order, kind)
    notes: list = []
    j = {"kind": kind, "model": model, "method": "POST", "format": fmt, "timeout": 300.0, "notes": notes}
    prompt = str(order.get("prompt") or "").strip()
    if kind == "speech":
        text = prompt
        if not text and f.get("line"):
            d = str(f.get("direction") or "").strip()
            text = (f"[{d}] " if d else "") + str(f["line"]).strip()
        if not spoken(text):
            raise Problem(f"The order {order.get('id', '')} has no words to say.")
        if len(text) > SPEECH_CHARS:
            raise Problem(f"{model} takes up to {SPEECH_CHARS:,} characters a request; split the line.")
        notes += tag_notes(text)
        body = {"text": text, "model_id": model}
        vs = _settings(f)
        if vs:
            body["voice_settings"] = vs
        for k, name in (("seed", "seed"), ("language", "language_code"), ("previous_text", "previous_text"),
                        ("next_text", "next_text")):
            if f.get(k) not in (None, ""):
                body[name] = int(f[k]) if k == "seed" else f[k]
        v = _voice(order, folder, keep=keep and need_voice)  # last: a voice is kept only for a line that can go out
        voice = v["id"]
        if v["note"]:
            notes.append(v["note"])
        if not voice and need_voice:
            raise _no_voice()
        vid = urllib.parse.quote(KEPT_PLACEHOLDER if v["keep"] else (voice or "VOICE_ID"), safe="")
        j.update(url=f"{BASE}/v1/text-to-speech/{vid}/with-timestamps?output_format={fmt}", json=body, voice=voice,
                 keep=v["keep"], said=[v["note"]] if v["kept"] else [])
    elif kind == "dialogue":
        body = {"inputs": _dialogue_inputs(order), "model_id": model}
        for r in body["inputs"]:
            notes += tag_notes(r["text"])
        st = _settings(f, dialogue=True)
        if st:
            body["settings"] = st
        if f.get("seed") is not None:
            body["seed"] = int(f["seed"])
        if f.get("language"):
            body["language_code"] = f["language"]
        notes.append("Dialogue segments leak their neighbours' words: cut lines at the longest silence between the "
                     "timed words (our note on voice acting).")
        j.update(url=f"{BASE}/v1/text-to-dialogue/with-timestamps?output_format={fmt}", json=body)
    elif kind == "design":
        desc, sample = _design_parts(order)
        if not desc:
            raise Problem("Voice design needs a description of the voice (fields.describe, or the prompt).")
        body = {"voice_description": desc, "model_id": model, "should_enhance": bool(f.get("enhance", False))}
        lo, hi = DESIGN_TEXT
        if len(sample) >= lo:
            body["text"] = _fit(sample, lo, hi)
            if body["text"] != sample:
                notes.append(f"The sample was cut to {len(body['text'])} characters at a sentence end (the most "
                             f"voice design speaks is {hi}).")
        else:
            body["auto_generate_text"] = True
            if sample:
                notes.append(f"The sample has {len(sample)} characters and voice design speaks {lo} to {hi}, so "
                             "ElevenLabs writes its own. Give a longer sample to hear the voice say your words.")
        for k in ("seed", "guidance_scale", "loudness", "quality"):
            if f.get(k) is not None:
                body[k] = int(f[k]) if k == "seed" else float(f[k])
        notes.append("ElevenLabs says designed voices work on v4 but may act less well there than on earlier models.")
        j.update(url=f"{BASE}/v1/text-to-voice/design?output_format={fmt}", json=body, description=desc)
    elif kind == "sfx":
        if not prompt:
            raise Problem(f"The order {order.get('id', '')} does not describe the sound.")
        body = {"text": prompt, "model_id": model}
        dur = f.get("duration_seconds", f.get("duration"))
        if dur not in (None, ""):
            lo, hi = SFX_SECONDS
            d = float(dur)
            body["duration_seconds"] = round(max(lo, min(hi, d)), 2)
            if body["duration_seconds"] != d:
                notes.append(f"The length was set to {body['duration_seconds']} s: an effect runs {lo} to {hi} s.")
        if f.get("loop"):
            body["loop"] = True
        if f.get("prompt_influence") is not None:
            body["prompt_influence"] = float(f["prompt_influence"])
        j.update(url=f"{BASE}/v1/sound-generation?output_format={fmt}", json=body)
    elif kind == "music":
        body = {"model_id": model, "with_timestamps": True}
        plan = f.get("composition_plan")
        if isinstance(plan, dict):
            body["composition_plan"] = plan
        else:
            if not prompt:
                raise Problem(f"The order {order.get('id', '')} has no prompt for the song.")
            body["prompt"] = prompt
            ms = f.get("music_length_ms")
            if ms is None and f.get("duration") not in (None, ""):
                ms = float(f["duration"]) * 1000
            if ms is not None:
                body["music_length_ms"] = int(max(MUSIC_MS[0], min(MUSIC_MS[1], float(ms))))
            if f.get("instrumental"):
                body["force_instrumental"] = True
        if f.get("seed") is not None and "composition_plan" in body:
            body["seed"] = int(f["seed"])
        q = f"?output_format={fmt}" if f.get("output_format") else ""
        j.update(url=f"{BASE}/v1/music/detailed{q}", json=body, timeout=900.0)
        notes.append("Real song lyrics and famous recordings were refused as copyrighted in our tests.")
    else:  # align
        audio = _audio_in(order, folder)
        text = prompt or str(f.get("text") or "").strip()
        if not text:
            raise Problem("Word timing needs the words: put the lyric (or the spoken text) in the order's prompt.")
        j.update(url=f"{BASE}/v1/forced-alignment", form={"text": text}, files={"file": audio}, timeout=900.0)
    return j


# ------------------------------------------------------------------ reading the answers

def _ext(fmt: str) -> str:
    codec = fmt.split("_", 1)[0]
    return {"mp3": ".mp3", "wav": ".wav", "pcm": ".wav", "opus": ".opus", "ulaw": ".ulaw", "alaw": ".alaw"}.get(codec, ".bin")


def _wav(raw: bytes, fmt: str) -> bytes:
    """pcm_RATE comes back as bare 16-bit mono samples: give it a WAV header so every player opens it."""
    if not fmt.startswith("pcm_"):
        return raw
    rate = int(fmt.split("_")[1])
    return (b"RIFF" + struct.pack("<I", 36 + len(raw)) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16)
            + b"data" + struct.pack("<I", len(raw)) + raw)


def words_from_characters(alignment: dict) -> list:
    """Word times from character times ({characters, character_start_times_seconds, character_end_times_seconds}),
    with the audio tags left out."""
    if not isinstance(alignment, dict):
        return []
    chars = alignment.get("characters") or []
    a = alignment.get("character_start_times_seconds") or []
    b = alignment.get("character_end_times_seconds") or []
    words, cur, depth = [], None, 0
    for ch, t0, t1 in zip(chars, a, b):
        if ch == "[":
            depth += 1
        if depth or ch.isspace():
            if cur:
                words.append(cur)
                cur = None
            if ch == "]":
                depth = max(0, depth - 1)
            continue
        if cur is None:
            cur = {"w": ch, "start": float(t0), "end": float(t1)}
        else:
            cur["w"] += ch
            cur["end"] = float(t1)
    if cur:
        words.append(cur)
    return [{"w": w["w"], "start": r3(w["start"]), "end": r3(w["end"])} for w in words
            if re.search(r"\w", w["w"])]


def _json_of(raw: bytes) -> dict:
    try:
        data = json.loads(raw or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise Problem("ElevenLabs answered with something that is not JSON.")
    return data if isinstance(data, dict) else {"data": data}


def _parts(hdrs: dict, raw: bytes) -> list:
    """The parts of a multipart answer (music/detailed is multipart/mixed: JSON, then the audio): [(type, bytes)],
    split on the boundary bytes so the audio comes through byte for byte."""
    ctype = header(hdrs, "Content-Type")
    if not ctype.lower().startswith("multipart/"):
        return [(ctype.split(";")[0].strip().lower(), raw)]
    m = re.search(r'boundary="?([^";]+)"?', ctype, re.I)
    if not m:
        raise Problem("ElevenLabs answered in parts with no boundary, so the song could not be read.")
    out = []
    for chunk in raw.split(b"--" + m.group(1).strip().encode())[1:]:
        if chunk.startswith(b"--"):
            break
        chunk = chunk[2:] if chunk.startswith(b"\r\n") else chunk.lstrip(b"\n")
        head, sep, body = chunk.partition(b"\r\n\r\n")
        if not sep:
            head, sep, body = chunk.partition(b"\n\n")
        body = body[:-2] if body.endswith(b"\r\n") else body[:-1] if body.endswith(b"\n") else body
        t = re.search(rb"(?im)^content-type:\s*([^;\r\n]+)", head)
        out.append((t.group(1).decode("latin-1").strip().lower() if t else "application/octet-stream", body))
    return out


def _music_words(meta) -> list:
    """Word times anywhere in the music answer's JSON: a list of objects with a word and start and end times."""
    best = []

    def walk(node):
        nonlocal best
        if isinstance(node, list) and node and all(isinstance(x, dict) for x in node):
            rows = []
            for x in node:
                w = x.get("word") or x.get("text")
                s = x.get("start") if x.get("start") is not None else x.get("start_ms")
                e = x.get("end") if x.get("end") is not None else x.get("end_ms")
                if isinstance(w, str) and isinstance(s, (int, float)) and isinstance(e, (int, float)):
                    scale = 1000.0 if ("start_ms" in x and x.get("start") is None) else 1.0
                    rows.append({"w": w.strip(), "start": r3(s / scale), "end": r3(e / scale)})
            if len(rows) > len(best):
                best = rows
        if isinstance(node, dict):
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(meta)
    return best


def parse(j: dict, hdrs: dict, raw: bytes) -> tuple:
    """(outputs, meta) from an answer."""
    kind, fmt = j["kind"], j["format"]
    meta: dict = {"kind": kind, "model": j["model"], "notes": list(j["notes"])}
    if kind in ("speech", "dialogue"):
        data = _json_of(raw)
        if not data.get("audio_base64"):
            raise Problem(f"ElevenLabs answered with no audio: {json.dumps(shorten(data))[:300]}")
        audio = _wav(base64.b64decode(data["audio_base64"]), fmt)
        meta["words"] = words_from_characters(data.get("alignment") or {})
        if kind == "dialogue":
            meta["voice_segments"] = data.get("voice_segments") or []
        if j.get("voice"):
            meta["voice_id"] = j["voice"]
        return [{"data": audio, "ext": _ext(fmt)}], meta
    if kind == "design":
        data = _json_of(raw)
        outs, previews = [], []
        for n, p in enumerate(data.get("previews") or [], 1):
            if not isinstance(p, dict) or not p.get("audio_base_64"):
                continue
            ext = {"audio/mpeg": ".mp3", "audio/mp3": ".mp3", "audio/wav": ".wav"}.get(str(p.get("media_type") or ""),
                                                                                       _ext(fmt))
            row = {"preview": n, "generated_voice_id": p.get("generated_voice_id", ""),
                   "seconds": p.get("duration_secs"), "language": p.get("language")}
            previews.append(row)
            outs.append({"data": _wav(base64.b64decode(p["audio_base_64"]), fmt), "ext": ext, "meta": row})
        if not outs:
            raise Problem(f"Voice design gave no previews: {json.dumps(shorten(data))[:300]}")
        meta.update(description=j.get("description", ""), text=data.get("text", ""), previews=previews)
        return outs, meta
    if kind == "sfx":
        if not raw:
            raise Problem("ElevenLabs returned an empty sound.")
        return [{"data": _wav(raw, fmt), "ext": _ext(fmt)}], meta
    if kind == "music":
        outs, info = [], {}
        for ctype, payload in _parts(hdrs, raw):
            if ctype == "application/json":
                try:
                    info = json.loads(payload or b"{}")
                except (json.JSONDecodeError, UnicodeDecodeError):
                    info = {}
            elif payload and (ctype.startswith("audio/") or ctype == "application/octet-stream"):
                outs.append({"data": payload, "ext": {"audio/mpeg": ".mp3", "audio/wav": ".wav"}.get(ctype, ".mp3")})
        if not outs:
            raise Problem("ElevenLabs Music answered with no audio part.")
        meta["song"] = info
        meta["words"] = _music_words(info)
        song_id = header(hdrs, "song-id")
        if song_id:
            meta["song_id"] = song_id
        return outs, meta
    data = _json_of(raw)  # align
    meta["words"] = align_words(data)
    meta["loss"] = data.get("loss")
    return [{"data": json.dumps(data, ensure_ascii=False).encode(), "ext": ".json"}], meta


def align_words(resp: dict) -> list:
    """The words of a forced-alignment answer ({"words": [{"text", "start", "end", "loss"}], "loss"})."""
    out = []
    for w in (resp or {}).get("words") or []:
        if not isinstance(w, dict):
            continue
        text = str(w.get("text") or "").strip()
        if not re.search(r"\w", text) or not isinstance(w.get("start"), (int, float)):
            continue
        end = w.get("end") if isinstance(w.get("end"), (int, float)) else w["start"]
        out.append({"w": text, "start": r3(w["start"]), "end": r3(max(w["start"], end)),
                    "loss": round(float(w["loss"]), 4) if isinstance(w.get("loss"), (int, float)) else None})
    return out


def ending(path) -> dict:
    """How a sound file ends, measured in 10 ms steps at 16 kHz: its length, the level of its last 50 ms against its
    loudest 50 ms, and how long before the end its last loud sound stops. "whole" is false when sound runs into
    the last 50 ms at speaking level, which is how a clipped word looks."""
    rate, step = 16000, 160
    x = media.pcm(path, rate=rate)
    n = len(x)
    if n < step * 5:
        return {"seconds": r3(n / rate), "whole": False, "why": "too short to measure"}

    def db(energy: float, count: int) -> float:
        p = energy / max(1, count)
        return 20 * math.log10(math.sqrt(p) / 32768) if p > 0 else -120.0

    energy = [sum(v * v for v in x[i:i + step]) for i in range(0, n - step + 1, step)]
    frames = [db(e, step) for e in energy]
    loud = max(db(sum(energy[k:k + 5]), 5 * step) for k in range(0, max(1, len(energy) - 4)))
    tail = db(sum(v * v for v in x[n - 5 * step:]), 5 * step)
    floor = max(loud - 35.0, -60.0)
    last = max((i for i, v in enumerate(frames) if v > floor), default=-1)
    quiet_ms = round((n - (last + 1) * step) * 1000 / rate) if last >= 0 else round(n * 1000 / rate)
    return {"seconds": r3(n / rate), "loudest_db": round(loud, 1), "tail_db": round(tail, 1),
            "quiet_end_ms": quiet_ms, "whole": quiet_ms >= 50 or tail <= floor}


# ------------------------------------------------------------------ the calls

def _call(j: dict, key: str) -> tuple:
    headers = {"xi-api-key": key, "Accept": "application/json" if j["kind"] in ("align", "design", "keep") else "*/*"}
    if "files" in j:
        body, ctype = multipart(j["form"], j["files"])
        headers["Content-Type"] = ctype
    else:
        body = j["json"]
    try:
        return request(j["method"], j["url"], headers, body, timeout=j["timeout"], secret=key,
                       once=True)  # ElevenLabs takes no idempotency key: a second copy is made and charged again
    except Problem as exc:
        text = str(exc)
        m = re.search(r"was refused \((\d{3})\): (.*)$", text, re.S)
        code, detail = (m.group(1), m.group(2).strip()[:300]) if m else ("", text[-300:])
        if "quota_exceeded" in text:
            raise Problem(f"ElevenLabs refused (HTTP {code}): the account has too few credits for this request "
                          f"(quota_exceeded). Add credits or wait for the monthly reset, then send it again. {detail}")
        if code in ("401", "403"):
            raise Problem(f"ElevenLabs refused the key (HTTP {code}). Store a working one with: si01.py key set "
                          f"ELEVENLABS_API_KEY. {detail}")
        raise


def send(order: dict, folder) -> dict:
    """Make the call, keep what came back in orders/landed/, and return it: {"id", "status": "done", "outputs"}.
    poll() hands the same result back again later. When this call kept the film's designed voice first, "said" holds
    the sentence that says so (notes.md has it too)."""
    j = request_for(order, folder, keep=True)
    key = keys.need(KEY, f"ElevenLabs ({WHAT[j['kind']]})")
    try:
        status, hdrs, raw = _call(j, key)
    except Problem as exc:
        if j.get("said"):  # the voice was kept and recorded; the line itself was refused
            raise Problem(" ".join(j["said"]) + f" Then ElevenLabs refused the line: {exc}")
        raise
    try:
        outputs, meta = parse(j, hdrs, raw)
    except Problem as exc:  # it was made (HTTP 2xx) and its answer cannot be read: never sent again by itself
        raise Unanswered(f"ElevenLabs answered and the answer could not be read ({exc}). It may be in the "
                         "account's history; it is not sent again by itself.") from None
    rid = header(hdrs, "request-id") or f"el-{uuid.uuid4().hex[:12]}"
    if header(hdrs, "history-item-id"):
        meta["history_item_id"] = header(hdrs, "history-item-id")
    files = land(folder, order, rid, outputs, meta)
    ends = {}
    for p in files:
        if p.suffix.lower() in (".mp3", ".wav", ".opus"):
            try:
                ends[p.name] = ending(p)
            except Problem as exc:
                ends[p.name] = {"why": str(exc)[:200]}
    if ends:
        amend(folder, order, rid, {"endings": ends})
    got = poll(order, {"id": rid}, folder)  # the answer is here already: hand it over now (make saves it at once)
    res = {"id": rid, "status": "done", "outputs": got["outputs"], "meta": got.get("meta", {})}
    if j.get("said"):
        res["said"] = list(j["said"])
    return res


def poll(order: dict, req: dict, folder) -> dict:
    """ElevenLabs answers within the request: hand back what send() kept."""
    rid = str((req or {}).get("id") or "")
    kept = landed(folder, order, rid) if rid else None
    if kept is None or not kept["outputs"]:
        return {"status": "failed", "outputs": [], "error": "This ElevenLabs answer was not kept (the run stopped "
                "before it was saved). Send the order again."}
    ends = kept["meta"].get("endings") or {}
    outs = []
    for o in kept["outputs"]:
        row = dict(o)
        if o.get("kept") in ends:
            row["meta"] = {**(o.get("meta") or {}), "ending": ends[o["kept"]]}
        outs.append(row)
    facts = {k: v for k, v in kept["meta"].items() if k in ("words", "previews", "voice_id", "song_id", "notes")}
    return {"status": "done", "outputs": outs, "error": "", "meta": facts}


def preview(order: dict, folder) -> dict:
    j = request_for(order, folder, need_voice=False)
    out = {"route": "elevenlabs", "service": "ElevenLabs", "key": KEY, "kind": j["kind"], "model": j["model"],
           "method": j["method"], "url": j["url"], "headers": {"xi-api-key": "****"},
           "answer": "within the request; the result is kept in orders/landed/ for make to collect",
           "notes": list(j["notes"]), "tested": j["kind"] in LIVE and LIVE[j["kind"]].get("ok", False),
           "docs": DOCS}
    if "files" in j:
        out["headers"]["Content-Type"] = "multipart/form-data"
        out["body"] = {"form": shorten(j["form"]),
                       "files": {k: f"{Path(v).name}, {Path(v).stat().st_size:,} bytes" for k, v in j["files"].items()}}
    else:
        out["headers"]["Content-Type"] = "application/json"
        out["body"] = shorten(j["json"])
    if j["kind"] == "speech" and not j.get("voice"):
        out["notes"].append(_no_voice().args[0])
    if j.get("keep"):  # the call make sends once before the line: the film's designed voice into the person's voices
        k = j["keep"]
        out["first"] = {"method": "POST", "url": KEEP_URL,
                        "headers": {"xi-api-key": "****", "Content-Type": "application/json"},
                        "body": {"voice_name": k["name"], "voice_description": k["description"],
                                 "generated_voice_id": k["generated"]},
                        "tested": LIVE["keep"]["ok"]}
    return out


# ------------------------------------------------------------------ direct use (the song map, a picked voice)

def align(audio, text: str, timeout: float = 900.0) -> dict:
    """Forced alignment of known words against a recording: the answer as ElevenLabs gives it
    ({"words": [{"text", "start", "end", "loss"}], "characters": [...], "loss"}). Billed by the second of audio."""
    p = Path(audio)
    if not p.is_file():
        raise Problem(f"{p} does not exist.")
    if not str(text or "").strip():
        raise Problem("Word timing needs the words.")
    key = keys.need(KEY, "Word timing from ElevenLabs")
    j = {"kind": "align", "method": "POST", "url": f"{BASE}/v1/forced-alignment", "form": {"text": text},
         "files": {"file": p}, "timeout": timeout}
    status, hdrs, raw = _call(j, key)
    return _json_of(raw)


def keep_voice(generated_voice_id: str, name: str, description: str, labels: dict | None = None) -> str:
    """Add a designed voice the person picked to their own ElevenLabs voices (private to their account; nothing is
    shared or published). Returns the new voice id, which a voice order then takes as fields.voice_id."""
    if not generated_voice_id or not name or not description:
        raise Problem("Keeping a voice needs the preview's generated_voice_id, a name and the description.")
    key = keys.need(KEY, "Keeping a designed voice")
    body = {"voice_name": name, "voice_description": description, "generated_voice_id": generated_voice_id}
    if labels:
        body["labels"] = labels
    status, hdrs, raw = _call({"kind": "keep", "method": "POST", "url": KEEP_URL, "json": body, "timeout": 120.0}, key)
    vid = _json_of(raw).get("voice_id", "")
    if not vid:
        raise Problem("ElevenLabs kept no voice: its answer had no voice_id.")
    return vid
