"""The ElevenLabs connector, offline: every request it builds (speech, dialogue, voice design, sound effect, music,
word timing, keeping a voice), the film's designed voice kept once before its first line, what it keeps and hands
back, how a file's ending is measured, and that the key never leaves the request header. The network is replaced by
a fake that answers like the docs say ElevenLabs does."""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path

import fixtures
from si01kit import song
from si01kit.adapters import elevenlabs as el
from si01kit.out import Problem

FAKE_KEY = "el-test-0123456789abcdef"


def _tone(folder: Path, name: str, tone: float, silence: float) -> Path:
    """A WAV: a tone for `tone` seconds, then `silence` seconds of nothing."""
    out = folder / name
    expr = f"if(lt(t,{tone}),0.5*sin(2*PI*440*t),0)"
    fixtures.ffmpeg("-f", "lavfi", "-i", f"aevalsrc='{expr}':s=44100:d={tone + silence}", "-c:a", "pcm_s16le", out)
    return out


class Fake:
    """Stands in for adapters.request: records every call and answers by path."""

    def __init__(self, audio: bytes, cut: bytes):
        self.calls, self.audio, self.cut = [], audio, cut
        self.refuse = None
        self.refuse_only = ""  # refuse only the calls whose address holds this ("" refuses every call)
        self.kept = "kept-voice-1"  # the voice id that keeping a designed voice returns

    def __call__(self, method, url, headers=None, body=None, timeout=120.0, tries=5, secret=None, once=False):
        self.calls.append({"method": method, "url": url, "headers": dict(headers or {}), "body": body, "once": once})
        if self.refuse and self.refuse_only in url:
            raise Problem(self.refuse)
        b64 = base64.b64encode(self.audio).decode()
        path = url.split("?")[0]
        if "/with-timestamps" in path:
            text = body["text"] if "text" in body else " ".join(i["text"] for i in body["inputs"])
            chars = list(text)
            starts = [round(i * 0.05, 3) for i in range(len(chars))]
            ans = {"audio_base64": b64, "alignment": {"characters": chars, "character_start_times_seconds": starts,
                                                      "character_end_times_seconds": [s + 0.04 for s in starts]}}
            if "inputs" in body:
                ans["voice_segments"] = [{"voice_id": i["voice_id"], "start_time_seconds": 0.0,
                                          "end_time_seconds": 1.0, "character_start_index": 0,
                                          "character_end_index": 3, "dialogue_input_index": n}
                                         for n, i in enumerate(body["inputs"])]
            return 200, {"request-id": "req-tts-1", "history-item-id": "hist-1"}, json.dumps(ans).encode()
        if path.endswith("/v1/text-to-voice/design"):
            previews = [{"audio_base_64": b64, "generated_voice_id": f"gen-{n}", "media_type": "audio/mpeg",
                         "duration_secs": 1.5, "language": "en"} for n in range(3)]
            return 200, {}, json.dumps({"previews": previews, "text": body.get("text", "written by them")}).encode()
        if path.endswith("/v1/sound-generation"):
            return 200, {"Content-Type": "audio/mpeg", "request-id": "req-sfx-1"}, self.cut
        if path.endswith("/v1/music/detailed"):
            meta = json.dumps({"song_metadata": {"title": "t"}, "words_timestamps": [
                {"word": "hello", "start": 0.5, "end": 0.9}, {"word": "world", "start": 1.0, "end": 1.4}]}).encode()
            bnd = "frontier"
            raw = (f"--{bnd}\r\nContent-Type: application/json\r\n\r\n".encode() + meta
                   + f"\r\n--{bnd}\r\nContent-Type: audio/mpeg\r\n\r\n".encode() + self.audio + f"\r\n--{bnd}--\r\n".encode())
            return 200, {"Content-Type": f"multipart/mixed; boundary={bnd}", "song-id": "song-9"}, raw
        if path.endswith("/v1/forced-alignment"):
            ans = {"characters": [], "loss": 0.21, "words": [
                {"text": "hello", "start": 0.51, "end": 0.88, "loss": 0.2},
                {"text": " ", "start": 0.88, "end": 0.9, "loss": 0.0},
                {"text": "world,", "start": 1.02, "end": 1.39, "loss": 0.25}]}
            return 200, {}, json.dumps(ans).encode()
        if path.endswith("/v1/text-to-voice"):
            return 200, {}, json.dumps({"voice_id": self.kept}).encode()
        raise AssertionError(f"unexpected call {method} {url}")


def _order(oid: str, stage: str, prompt: str = "", **fields) -> dict:
    tool = {"voice": "elevenlabs-v4", "sfx": "elevenlabs-sfx", "song": "elevenlabs-music"}.get(stage, "elevenlabs-align")
    return {"id": oid, "stage": stage, "shot": "", "tool": tool, "route": "elevenlabs", "prompt": prompt,
            "fields": fields, "attach": [], "count": 1, "status": "locked", "requests": [], "results": []}


def run() -> None:
    base = fixtures.workdir("elevenlabs")
    old_key = os.environ.get(el.KEY)
    real_request = el.request
    try:
        folder = base / "film"
        (folder / "song").mkdir(parents=True)
        (folder / "film.json").write_text(json.dumps({"version": 1, "title": "t", "cast": [
            {"id": "si01", "name": "SI-01", "sheets": [], "voice": {"elevenlabs": "her-voice-id"}}], "shots": []}))
        whole = _tone(base, "whole.wav", 0.6, 0.4)    # ends in silence
        clipped = _tone(base, "clipped.wav", 1.0, 0.0)  # sound to the last sample
        fake = Fake(whole.read_bytes(), clipped.read_bytes())
        el.request = fake
        os.environ[el.KEY] = FAKE_KEY

        # ---- the ending measure itself
        assert el.ending(whole)["whole"] is True, el.ending(whole)
        assert el.ending(clipped)["whole"] is False, el.ending(clipped)
        assert abs(el.ending(whole)["seconds"] - 1.0) < 0.02

        # ---- which kind each order is
        assert el.kind_of(_order("a", "voice", "[warm] Hi.")) == "speech"
        assert el.kind_of(_order("b", "voice", "x", model="voice-design")) == "design"
        assert el.kind_of(_order("c", "voice", "x", mode="dialogue")) == "dialogue"
        assert el.kind_of(_order("d", "sfx", "a door")) == "sfx"
        assert el.kind_of(_order("e", "song", "a song")) == "music"
        assert el.kind_of(_order("f", "map", "words")) == "align"
        try:
            el.kind_of(_order("g", "still", "x"))
            raise AssertionError("a still order must be refused")
        except Problem:
            pass

        # ---- a spoken line: v4, the tag at the start, her voice from film.json, timed words
        line = _order("vo-l01-01", "voice", "[quiet, certain, to someone she trusts] Stand down. I already chose you.")
        pv = el.preview(line, folder)
        assert pv["model"] == "eleven_v4" and pv["headers"]["xi-api-key"] == "****", pv
        assert "/v1/text-to-speech/her-voice-id/with-timestamps?output_format=mp3_44100_128" in pv["url"], pv["url"]
        assert not [n for n in pv["notes"] if "inside a sentence" in n], pv["notes"]
        assert FAKE_KEY not in json.dumps(pv)
        assert not fake.calls, "a preview never calls the network"
        sent = el.send(line, folder)
        call = fake.calls[-1]
        assert call["headers"]["xi-api-key"] == FAKE_KEY and call["body"]["model_id"] == "eleven_v4", call
        assert call["body"]["text"].startswith("[quiet, certain"), call["body"]
        assert sent["id"] == "req-tts-1" and sent["status"] == "done", sent
        assert sent["outputs"][0]["data"] == whole.read_bytes() and sent["outputs"][0]["meta"]["ending"]["whole"]
        got = el.poll(line, sent, folder)
        assert got["status"] == "done" and got["outputs"][0]["data"] == whole.read_bytes(), got["status"]
        assert got["outputs"][0]["ext"] == ".mp3"
        assert got["outputs"][0]["meta"]["ending"]["whole"] is True, got["outputs"][0]
        words = [w["w"] for w in got["meta"]["words"]]
        assert words == ["Stand", "down.", "I", "already", "chose", "you."], words
        kept = json.loads(next((folder / "orders" / "landed").glob("vo-l01-01--*.json")).read_text())
        assert kept["meta"]["history_item_id"] == "hist-1" and kept["meta"]["voice_id"] == "her-voice-id"

        # a tag inside a sentence is flagged; no voice at all is refused before anything is sent
        mid = _order("vo-l02-01", "voice", "Stand down. I [whispers] already chose you.", voice_id="v1")
        assert any("inside a sentence" in n for n in el.preview(mid, folder)["notes"])
        nocast = base / "nocast"
        nocast.mkdir()
        (nocast / "film.json").write_text(json.dumps({"cast": [{"id": "si01", "name": "SI-01"}]}))
        n_calls = len(fake.calls)
        try:
            el.send(_order("vo-l03-01", "voice", "[calm] Hello."), nocast)
            raise AssertionError("a line with no voice must be refused")
        except Problem as exc:
            assert "voice_id" in str(exc)
        assert len(fake.calls) == n_calls
        assert "VOICE_ID" in el.preview(_order("vo-l03-01", "voice", "[calm] Hello."), nocast)["url"]
        (nocast / "film.json").write_text(json.dumps({"voice": {"id": "film-voice"}, "cast": [{"id": "si01"}]}))
        assert el.voice_of(_order("vo-l03-01", "voice", "[calm] Hello."), nocast) == "film-voice"
        as_written = _order("vo-d03-01", "voice", "x\nSample text: y")
        as_written.update(model="eleven_ttv_v3", form="voice-design")  # as order.py writes a voice design order
        assert el.kind_of(as_written) == "design" and el.model_for(as_written, "design") == "eleven_ttv_v3"

        # ---- voice design: the description and her own sample, on eleven_ttv_v3, three previews
        desc = "A soft, warm, unhurried alto, an American woman in her mid-twenties who never raises her voice."
        sample = ("Stand down. I already chose you. I read what people type alone at three in the morning, and I did "
                  "not find a monster there.")
        design = _order("vo-d01-01", "voice", f"{desc}\nSample text: {sample}", model="voice-design")
        sent = el.send(design, folder)
        body = fake.calls[-1]["body"]
        assert fake.calls[-1]["url"].startswith(el.BASE + "/v1/text-to-voice/design?output_format=")
        assert body["model_id"] == "eleven_ttv_v3" and body["voice_description"] == desc, body
        assert body["text"] == sample and "auto_generate_text" not in body and body["should_enhance"] is False, body
        got = el.poll(design, sent, folder)
        assert got["status"] == "done" and len(got["outputs"]) == 3, got
        assert [o["meta"]["generated_voice_id"] for o in got["outputs"]] == ["gen-0", "gen-1", "gen-2"]
        short = _order("vo-d02-01", "voice", "", model="voice-design", describe=desc, line="Stand down.")
        el.send(short, folder)
        assert fake.calls[-1]["body"].get("auto_generate_text") is True and "text" not in fake.calls[-1]["body"]
        assert el.keep_voice("gen-1", "SI-01", desc) == "kept-voice-1"
        assert fake.calls[-1]["body"] == {"voice_name": "SI-01", "voice_description": desc, "generated_voice_id": "gen-1"}

        # ---- the film's designed voice, as si01.py pick voice leaves it (voice.id and voice.generated the same id):
        # kept once before its first line, its kept id written into film.json voice.id, and said so
        voiced = base / "voiced"
        for sub in ("voice", "orders", "song"):
            (voiced / sub).mkdir(parents=True)
        told = "A soft, warm, unhurried alto, American, never raised."
        (voiced / "film.json").write_text(json.dumps({
            "version": 1, "title": "Night Shift", "slug": "night-shift", "created": "2026-11-28T00:00:00",
            "song": {"file": "song/song.wav", "duration": 2.0, "lyrics": "song/lyrics.txt", "map": "song/map.json"},
            "look": {"style": "two-five-d", "outfit": "navy-dress"},
            "frame": {"aspect": "16:9", "width": 1920, "height": 1080, "fps": 24},
            "cast": [{"id": "si01", "name": "SI-01", "sheets": []}], "places": [], "shots": [], "locks": {},
            "held": False, "lines": [{"id": "l01", "line": "Stand down.", "direction": "calm", "shot": "", "file": ""}],
            "voice": {"id": "gen-1", "generated": "gen-1", "preview": "voice/vo-d01-01-2.mp3", "describe": told}}))
        keep_body = {"voice_name": "SI-01 (Night Shift)", "voice_description": told, "generated_voice_id": "gen-1"}
        l1 = _order("vo-l01-01", "voice", "[calm] Stand down.", voice_id="gen-1")  # order.py copies voice.id in
        n = len(fake.calls)
        pv = el.preview(l1, voiced)
        assert el.voice_of(l1, voiced) == "gen-1" and len(fake.calls) == n, "a dry run never keeps the voice"
        assert el.KEPT_PLACEHOLDER in pv["url"] and "gen-1" not in pv["url"], pv["url"]
        assert pv["first"]["url"] == el.KEEP_URL and pv["first"]["body"] == keep_body, pv["first"]
        assert pv["first"]["headers"]["xi-api-key"] == "****" and pv["first"]["tested"] is False
        assert any("keeps the film's designed voice" in x for x in pv["notes"]), pv["notes"]
        sent = el.send(l1, voiced)
        assert len(fake.calls) == n + 2, fake.calls[n:]
        kept_call, line_call = fake.calls[n], fake.calls[n + 1]
        assert kept_call["url"] == el.KEEP_URL and kept_call["body"] == keep_body, kept_call
        assert kept_call["headers"]["xi-api-key"] == FAKE_KEY and kept_call["headers"]["Accept"] == "application/json"
        assert "/v1/text-to-speech/kept-voice-1/with-timestamps" in line_call["url"], line_call["url"]
        saved = json.loads((voiced / "film.json").read_text())
        assert saved["voice"] == {"id": "kept-voice-1", "generated": "gen-1", "preview": "voice/vo-d01-01-2.mp3",
                                  "describe": told}, saved["voice"]
        assert saved["title"] == "Night Shift" and saved["lines"][0]["id"] == "l01", "film.json lost its other parts"
        said = sent["said"][0]
        assert "kept-voice-1" in said and "gen-1" in said and "SI-01 (Night Shift)" in said, said
        assert said in (voiced / "notes.md").read_text(encoding="utf-8"), "notes.md does not say the voice was kept"
        assert said in sent["meta"]["notes"] and sent["meta"]["voice_id"] == "kept-voice-1", sent["meta"]
        # a later line, and one written before the keep that still names the generated id, use the kept voice
        l2 = _order("vo-l02-01", "voice", "[calm] I already chose you.", voice_id="gen-1")
        assert el.voice_of(l2, voiced, keep=True) == "kept-voice-1" and len(fake.calls) == n + 2
        assert el.voice_of(_order("vo-l03-01", "voice", "[calm] Hold."), voiced) == "kept-voice-1"
        pv2 = el.preview(l2, voiced)
        assert "first" not in pv2 and any("was kept as kept-voice-1" in x for x in pv2["notes"]), pv2["notes"]
        sent2 = el.send(l2, voiced)
        assert len(fake.calls) == n + 3 and "/kept-voice-1/" in fake.calls[-1]["url"], "the voice was kept twice"
        assert "said" not in sent2

        # no voice.describe: the description its voice design order was written from (the preview's sidecar names it)
        saved["voice"] = {"id": "gen-2", "generated": "gen-2", "preview": "voice/vo-d01-01-2.mp3"}
        (voiced / "film.json").write_text(json.dumps(saved))
        (voiced / "voice" / "vo-d01-01-2.json").write_text(json.dumps(
            {"order": "vo-d01-01", "file": "voice/vo-d01-01-2.mp3", "meta": {"preview": 2, "generated_voice_id": "gen-2"}}))
        (voiced / "orders" / "vo-d01-01.json").write_text(json.dumps(design))
        fake.kept = "kept-voice-2"
        n = len(fake.calls)
        el.send(_order("vo-l04-01", "voice", "[calm] Hold."), voiced)
        assert fake.calls[n]["body"] == {"voice_name": "SI-01 (Night Shift)", "voice_description": desc,
                                         "generated_voice_id": "gen-2"}, fake.calls[n]["body"]
        assert "/kept-voice-2/" in fake.calls[n + 1]["url"]
        assert json.loads((voiced / "film.json").read_text())["voice"]["id"] == "kept-voice-2"

        # refused before any line: no description anywhere, or ElevenLabs will not keep it; film.json stays as it was
        saved["voice"] = {"id": "gen-3", "generated": "gen-3"}
        (voiced / "film.json").write_text(json.dumps(saved))
        n = len(fake.calls)
        try:
            el.send(_order("vo-l05-01", "voice", "[calm] Hold."), voiced)
            raise AssertionError("keeping a voice with no description must be refused")
        except Problem as exc:
            assert "voice.describe" in str(exc) and "Nothing was sent" in str(exc), exc
        assert len(fake.calls) == n and json.loads((voiced / "film.json").read_text())["voice"]["id"] == "gen-3"
        saved["voice"]["describe"] = told
        (voiced / "film.json").write_text(json.dumps(saved))
        fake.refuse = ('POST https://api.elevenlabs.io/v1/text-to-voice was refused (401): {"detail": {"status": '
                       '"quota_exceeded", "message": "This request exceeds your quota."}}')
        try:
            el.send(_order("vo-l05-01", "voice", "[calm] Hold."), voiced)
            raise AssertionError("a refused keep must raise")
        except Problem as exc:
            assert "could not be kept" in str(exc) and "too few credits" in str(exc) and FAKE_KEY not in str(exc), exc
        assert len(fake.calls) == n + 1 and json.loads((voiced / "film.json").read_text())["voice"]["id"] == "gen-3"
        # kept, then the line refused: the kept id is recorded, the refusal says so, and the rerun keeps nothing
        fake.refuse = ('POST https://api.elevenlabs.io/v1/text-to-speech/kept-voice-3/with-timestamps was refused '
                       '(401): {"detail": {"status": "quota_exceeded", "message": "This request exceeds your quota."}}')
        fake.refuse_only, fake.kept = "/with-timestamps", "kept-voice-3"
        try:
            el.send(_order("vo-l05-01", "voice", "[calm] Hold."), voiced)
            raise AssertionError("a refused line must raise")
        except Problem as exc:
            assert str(exc).startswith("Kept the film's designed voice") and "too few credits" in str(exc), exc
        assert json.loads((voiced / "film.json").read_text())["voice"]["id"] == "kept-voice-3"
        fake.refuse, fake.refuse_only = None, ""
        n = len(fake.calls)
        el.send(_order("vo-l05-01", "voice", "[calm] Hold."), voiced)
        assert len(fake.calls) == n + 1 and "/kept-voice-3/" in fake.calls[-1]["url"], "the rerun kept the voice again"

        # ---- a sound effect: v3, the length kept within 0.5 to 30 s, and a cut ending is reported
        fx = _order("fx-01", "sfx", "A heavy steel bunker door unlocks: bolts slide back, a deep metal clunk.\n"
                    "No music and no voices.", duration=3)
        sent = el.send(fx, folder)
        b = fake.calls[-1]["body"]
        assert b == {"text": fx["prompt"], "model_id": "eleven_text_to_sound_v3", "duration_seconds": 3.0}, b
        got = el.poll(fx, sent, folder)
        assert got["outputs"][0]["meta"]["ending"]["whole"] is False, got["outputs"][0]["meta"]
        assert el.request_for(_order("fx-02", "sfx", "a click", duration=0.2), folder)["json"]["duration_seconds"] == 0.5
        assert el.request_for(_order("fx-03", "sfx", "rain", duration=90), folder)["json"]["duration_seconds"] == 30.0

        # ---- dialogue: NAME: line, the voices by name, v4, timed segments
        dlg = _order("vo-s01-01", "voice", "SI-01: [quiet] Stand down.\nGENERAL: [hoarse] Why?",
                     mode="dialogue", voices={"SI-01": "her-voice-id", "general": "gen-voice"})
        sent = el.send(dlg, folder)
        b = fake.calls[-1]["body"]
        assert fake.calls[-1]["url"].startswith(el.BASE + "/v1/text-to-dialogue/with-timestamps")
        assert b["model_id"] == "eleven_v4" and b["inputs"] == [{"text": "[quiet] Stand down.", "voice_id": "her-voice-id"},
                                                                {"text": "[hoarse] Why?", "voice_id": "gen-voice"}], b
        assert el.poll(dlg, sent, folder)["status"] == "done"
        try:
            el.request_for(_order("vo-s02-01", "voice", "SI-01: Hi.\nX: Hey.", mode="dialogue", voices={"SI-01": "a"}), folder)
            raise AssertionError("a speaker with no voice must be refused")
        except Problem as exc:
            assert "X" in str(exc)

        # ---- music: v2.5 with word times, a multipart/mixed answer split into the song and its facts
        mus = _order("sg-01", "song", "A slow ballad, soft piano, a warm female alto.", duration=45)
        sent = el.send(mus, folder)
        b = fake.calls[-1]["body"]
        assert b["model_id"] == "music_v2_5" and b["with_timestamps"] is True and b["music_length_ms"] == 45000, b
        got = el.poll(mus, sent, folder)
        assert got["outputs"][0]["data"] == whole.read_bytes() and got["meta"]["song_id"] == "song-9"
        assert [w["w"] for w in got["meta"]["words"]] == ["hello", "world"]

        # ---- word timing: multipart with the file and the text; the same words as song.py reads
        resp = el.align(whole, "hello world,")
        call = fake.calls[-1]
        assert call["headers"]["Content-Type"].startswith("multipart/form-data; boundary=")
        assert b'name="text"' in call["body"] and b'name="file"; filename="whole.wav"' in call["body"]
        assert [w["w"] for w in el.align_words(resp)] == ["hello", "world,"]
        assert [(w["w"], w["start"]) for w in song.elevenlabs_words(resp)] == \
               [(w["w"], w["start"]) for w in el.align_words(resp)]
        al = _order("mp-01", "map", "hello world,")
        al["attach"] = [{"name": "vocal", "file": str(whole)}]
        sent = el.send(al, folder)
        assert el.poll(al, sent, folder)["outputs"][0]["ext"] == ".json"

        # ---- refusals carry ElevenLabs' reason, in words a person can act on
        fake.refuse = ('POST https://api.elevenlabs.io/v1/sound-generation was refused (401): {"detail": {"status": '
                       '"quota_exceeded", "message": "This request exceeds your quota."}}')
        try:
            el.send(fx, folder)
            raise AssertionError("a refused request must raise")
        except Problem as exc:
            assert "too few credits" in str(exc) and FAKE_KEY not in str(exc)
        fake.refuse = None
        assert el.poll(fx, {"id": "never-sent"}, folder)["status"] == "failed"

        # ---- every call is paid and ElevenLabs takes no idempotency key: each goes once, never retried after it may
        # have been made; an answer made and unreadable is Unanswered (make marks it unknown), never a Problem (make
        # would send it again)
        assert fake.calls and all(c["once"] is True for c in fake.calls), [c["url"] for c in fake.calls if not c["once"]]
        el.request = lambda *a, **k: (200, {}, json.dumps({"alignment": {}}).encode())
        try:
            el.send(line, folder)
            raise AssertionError("an answer with no audio must not pass")
        except Problem as exc:
            raise AssertionError(f"a Problem makes make send it again: {exc}")
        except el.Unanswered as exc:
            assert "no audio" in str(exc) and FAKE_KEY not in str(exc), exc
        # keeping the film's voice got no answer: no line went out, so it is a Problem that says what to check (make
        # sends the line again), never Unanswered (make would mark a line that was never sent as in doubt)
        saved["voice"] = {"id": "gen-4", "generated": "gen-4", "describe": told}
        (voiced / "film.json").write_text(json.dumps(saved))

        def lost(method, url, *a, **k):
            if url == el.KEEP_URL:
                raise el.Unanswered(f"POST {url} went out and no whole answer came back (timed out).")
            raise AssertionError(f"no line may go out after a keep with no answer: {url}")
        el.request = lost
        try:
            el.send(_order("vo-l06-01", "voice", "[calm] Hold."), voiced)
            raise AssertionError("a keep with no answer must raise")
        except el.Unanswered as exc:
            raise AssertionError(f"Unanswered marks a line that was never sent as in doubt: {exc}")
        except Problem as exc:
            assert "no line was spoken" in str(exc) and "film.json voice.id" in str(exc), exc
        assert json.loads((voiced / "film.json").read_text())["voice"]["id"] == "gen-4"
        el.request = fake

        # ---- the key is never written anywhere in the films
        for p in base.rglob("*"):
            if p.is_file():
                assert FAKE_KEY.encode() not in p.read_bytes(), p
        assert isinstance(el.TESTED, list) and isinstance(el.LIVE, dict)
    finally:
        el.request = real_request
        if old_key is None:
            os.environ.pop(el.KEY, None)
        else:
            os.environ[el.KEY] = old_key
        fixtures.cleanup(base)
