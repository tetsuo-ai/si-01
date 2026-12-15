"""The song map, the slices and the stems.

The click song's tempo and beats from the pure-Python estimate, a given tempo, a hand-written Suno-style folder
(lyric alignment, beat and section map, stems), an ElevenLabs-style answer (the request itself is never sent), a fix
made in song/words.txt, the default source, other timing files, slices cut on the film's frame grid, whisper hearing
the vocal stem, and the stems command with a stand-in for Demucs.
"""

import array
import json
import os
import shutil
import subprocess
import sys
import types
import wave
from email.parser import BytesParser
from email.policy import default as email_policy
from pathlib import Path

import fixtures

WORDS = "hello world I saw the worst of you".split()


class Args:
    def __init__(self, **kw):
        self.film, self.source, self.dir, self.file, self.bpm, self.offset, self.stem = None, "", None, None, None, 0.0, "vocals"
        self.__dict__.update(kw)


def suno_alignment(first: float, ms: bool = False) -> dict:
    """Shaped like Suno's lyric alignment: each word's span, a tag and a line break inside the text, success flags."""
    rows = []
    for i, w in enumerate(WORDS):
        a, b = first + 0.5 * i, first + 0.5 * i + 0.35
        text = ("[Verse 1]\n" + w) if i == 0 else (" " + w)
        if ms:
            rows.append({"text": text, "startMs": int(round(a * 1000)), "endMs": int(round(b * 1000))})
        else:
            rows.append({"word": text, "start_s": a, "end_s": b, "success": w != "worst", "p_align": 0.9})
    return {"aligned_words": rows} if ms else {"id": "clip", "status": "complete", "words": rows}


def suno_analysis() -> dict:
    """Shaped like Suno's audio analysis: beats with bar positions, tempo, time signature, key, labelled sections."""
    return {"id": "clip", "status": "complete", "bpm": 120.0, "time_signature": "4/4", "key": "A minor",
            "beats": [{"time_s": round(0.5 * i, 3), "bar_position": i % 4 + 1} for i in range(32)],
            "sections": [{"label": "Verse", "start_s": 0.0, "end_s": 8.0, "duration_s": 8.0},
                         {"label": "Chorus", "start_s": 8.0, "duration_s": 8.0}],
            "terms": ["female vocal", "synth"], "labels": [{"label": "electronic", "score": 0.9}]}


def elevenlabs_answer() -> dict:
    """Shaped like ElevenLabs forced alignment's answer: characters, words with a loss each, and a loss overall."""
    words, chars = [], []
    for i, w in enumerate(WORDS):
        a = 1.02 + 0.5 * i
        text = w.capitalize() if i == 0 else (w + "." if i == len(WORDS) - 1 else w)
        words.append({"text": text, "start": round(a, 3), "end": round(a + 0.36, 3), "loss": 0.2})
        chars += [{"text": c, "start": round(a + 0.05 * k, 3), "end": round(a + 0.05 * (k + 1), 3)} for k, c in enumerate(w)]
    return {"characters": chars, "words": words, "loss": 0.31}


def read_map(folder: Path) -> dict:
    return json.loads((folder / "song" / "map.json").read_text(encoding="utf-8"))


def rows_of(folder: Path) -> list:
    text = (folder / "song" / "words.txt").read_text(encoding="utf-8")
    return [r.split() for r in text.splitlines() if r.strip() and not r.startswith("#")]


def near(t: float, grid: list, tol: float) -> bool:
    return min(abs(t - g) for g in grid) <= tol


def run():
    # Suno sends word pieces ("Tra" + "ining") with spaces and line breaks inside them: they join back into words.
    from si01kit import song as _song
    _r = _song.read_timing({"words": [{"word": "Tra", "start_s": 4.867, "end_s": 5.106, "success": True},
                                      {"word": "ining", "start_s": 5.106, "end_s": 5.505, "success": True},
                                      {"word": " complete", "start_s": 5.505, "end_s": 6.223, "success": True},
                                      {"word": "\nI", "start_s": 9.734, "end_s": 9.894, "success": True},
                                      {"word": "s", "start_s": 9.894, "end_s": 9.973, "success": False}]}, 252.28)
    assert [(w["w"], round(w["start"], 3), round(w["end"], 3), w["guess"], w["nl"]) for w in _r["words"]] == [
        ("Training", 4.867, 5.505, False, False), ("complete", 5.505, 6.223, False, False), ("Is", 9.734, 9.973, True, True)], _r["words"]
    from si01kit import film, song
    from si01kit.out import Problem

    folder = fixtures.film("song-test", shots=4)
    base = folder.parent
    keep_env = {k: os.environ.get(k) for k in ("XDG_CONFIG_HOME",)}
    os.environ["XDG_CONFIG_HOME"] = str(base / "config")  # no profile of this computer leaks into the test
    real_request, real_ready = song._elevenlabs_request, song.whisper_ready
    try:
        f = str(folder)
        clicks = [round(0.5 * i, 3) for i in range(int(fixtures.SONG_SECONDS / 0.5))]

        # 1. the pure-Python estimate on the click song (120 BPM, a louder click on each bar)
        res = song.cmd_map(Args(film=f, source="grid"))
        m = read_map(folder)
        assert song.validate(m) == [], song.validate(m)
        assert abs(m["bpm"] - fixtures.BPM) <= 2, m["bpm"]
        assert all(near(b, clicks, 0.04) for b in m["beats"]), m["beats"]
        missed = [c for c in clicks if not near(c, m["beats"], 0.04)]
        assert set(missed) <= {clicks[0], clicks[-1]}, missed
        assert len(m["downbeats"]) >= 7 and all(near(d, clicks[::4], 0.04) for d in m["downbeats"]), m["downbeats"]
        assert m["made"]["from"]["beats"] == "estimate" and res["result"]["bars"] == len(m["downbeats"])
        # the words of the last map are kept and matched to the lyric sheet
        assert [w["w"] for w in m["words"]] == WORDS and m["made"]["sheet"]["matched"] == 8, m["words"]
        assert len(m["lines"]) == 1 and m["lines"][0]["text"] == " ".join(WORDS)
        rows = rows_of(folder)
        assert len(rows) == 8 and rows[0][1] == "hello" and song.parse_clock(rows[0][0]) == 1.0, rows

        # 2. a given tempo: the first beat is found from the song; with --offset it is the one given
        song.cmd_map(Args(film=f, source="grid", bpm=120.0))
        m = read_map(folder)
        assert m["bpm"] == 120.0 and abs(m["beats"][0]) <= 0.04 and len(m["beats"]) == 32, m["beats"][:3]
        assert all(near(d, clicks[::4], 0.04) for d in m["downbeats"]), m["downbeats"]
        song.cmd_map(Args(film=f, source="grid", bpm=120.0, offset=0.5))
        m = read_map(folder)
        assert m["beats"][0] == 0.5 and m["downbeats"][:2] == [0.5, 2.5] and song.validate(m) == []
        argv = sys.argv
        sys.argv = ["si01.py", "map", "--from", "grid", "--bpm", "120", "--offset", "0"]  # an explicit 0 is kept
        try:
            res = song.cmd_map(Args(film=f, source="grid", bpm=120.0, offset=0.0))
        finally:
            sys.argv = argv
        assert read_map(folder)["beats"][:2] == [0.0, 0.5] and "found from" not in res["line"], res["line"]

        # 3. ElevenLabs forced alignment: the request is built and parsed here, never sent
        answer = elevenlabs_answer()
        heard = song.elevenlabs_words(answer)
        assert [w["w"] for w in heard][:2] == ["Hello", "world"] and heard[0]["start"] == 1.02
        sent = []

        def fake_request(audio, text):
            with wave.open(str(audio), "rb") as w:
                sent.append((text, w.getframerate(), w.getnchannels(), w.getnframes()))
            return answer

        song._elevenlabs_request = fake_request
        data = film.load(folder)
        data["held"] = True
        film.save(folder, data)
        try:
            song.cmd_map(Args(film=f, source="elevenlabs"))
            raise AssertionError("a held film must send nothing")
        except Problem:
            pass
        data["held"] = False
        film.save(folder, data)
        res = song.cmd_map(Args(film=f, source="elevenlabs"))
        m = read_map(folder)
        assert song.validate(m) == [] and m["source"] == "elevenlabs", (song.validate(m), m["source"])
        assert sent and sent[0][0] == " ".join(WORDS) and sent[0][1:3] == (16000, 1), sent
        assert abs(sent[0][3] / 16000 - fixtures.SONG_SECONDS) < 0.05
        assert [w["w"] for w in m["words"]] == WORDS and m["words"][0]["start"] == 1.02
        assert m["made"]["loss"] == 0.31 and m["made"]["from"]["beats"] == "grid", m["made"]
        song._elevenlabs_request = real_request
        clip = base / "body.wav"
        fixtures.ffmpeg("-f", "lavfi", "-i", "sine=f=440:d=0.2", clip)
        body, ctype = song._elevenlabs_body(clip, "hello world")
        msg = BytesParser(policy=email_policy).parsebytes(b"Content-Type: " + ctype.encode() + b"\r\n\r\n" + body)
        parts = {p.get_param("name", header="content-disposition"): p for p in msg.iter_parts()}
        assert parts["text"].get_content().strip() == "hello world"
        assert parts["file"].get_content() == clip.read_bytes() and parts["file"].get_content_type() == "audio/wav"

        # 4. a folder saved from Suno: alignment, beat and section map, stems (the song itself is not a stem)
        suno = base / "from-suno"
        suno.mkdir()
        (suno / "alignment.json").write_text(json.dumps(suno_alignment(8.5)), encoding="utf-8")
        (suno / "analysis.json").write_text(json.dumps(suno_analysis()), encoding="utf-8")
        fixtures.ffmpeg("-f", "lavfi", "-i", f"sine=f=330:d={fixtures.SONG_SECONDS}", "-ar", "44100",
                        suno / "song-test (Vocals).wav")
        fixtures.ffmpeg("-f", "lavfi", "-i", f"sine=f=110:d={fixtures.SONG_SECONDS}", "-c:a", "aac",
                        suno / "song-test (Instrumental).m4a")
        shutil.copy2(folder / "song" / "song.wav", suno / "song-test.wav")
        res = song.cmd_map(Args(film=f, source="suno", dir=str(suno)))
        m = read_map(folder)
        assert song.validate(m) == [], song.validate(m)
        assert m["source"] == "suno" and m["made"]["from"] == {"words": "suno", "beats": "suno", "sections": "suno"}
        assert m["bpm"] == 120.0 and len(m["beats"]) == 32 and m["downbeats"] == [2.0 * i for i in range(8)]
        assert [(s["name"], s["start"], s["end"]) for s in m["sections"]] == [("verse", 0.0, 8.0), ("chorus", 8.0, 16.0)]
        assert [w["w"] for w in m["words"]] == WORDS and m["words"][0]["start"] == 8.5
        assert [w["w"] for w in m["words"] if w.get("guess")] == ["worst"]
        assert m["made"]["key"] == "A minor" and m["made"]["beats_per_bar"] == 4
        assert sorted(res["result"]["stems"]) == ["instrumental", "vocals"], res["result"]["stems"]
        for name in ("vocals", "instrumental"):
            info = fixtures_info(folder / "song" / "stems" / f"{name}.wav")
            assert info == (48000, 2) and True, info
        rows = rows_of(folder)
        assert rows[5] == ["0:11.000", "worst", "?"], rows[5]
        # the same alignment in milliseconds under other keys; beats and sections stay from the last map
        suno_ms = base / "from-suno-ms"
        suno_ms.mkdir()
        (suno_ms / "words.json").write_text(json.dumps(suno_alignment(8.5, ms=True)), encoding="utf-8")
        song.cmd_map(Args(film=f, source="suno", dir=str(suno_ms)))
        m = read_map(folder)
        assert song.validate(m) == [] and m["words"][0]["start"] == 8.5 and m["words"][-1]["end"] == 12.35
        assert m["made"]["from"]["beats"] == "suno" and len(m["sections"]) == 2

        # 5. slices: on the frame grid, 0.2 s of handle each side, clamped at the song's end
        data = film.load(folder)
        for s in data["shots"]:
            s["kind"] = {"s03": "sung", "s04": "talk"}.get(s["id"], "shot")
        film.save(folder, data)
        res = song.cmd_slice(Args(film=f, shot="s03"))
        out = folder / "song" / "slices" / "s03.wav"
        with wave.open(str(out), "rb") as w:
            assert (w.getframerate(), w.getnchannels(), w.getnframes()) == (48000, 2, 106 * 2000), w.getnframes()
        r = res["result"]
        assert (r["start_frame"], r["end_frame"], r["frames"], r["lead_frames"], r["tail_frames"]) == (187, 293, 106, 5, 5), r
        assert r["first_word"]["w"] == "hello" and r["first_word"]["at"] == 0.708, r["first_word"]
        assert r["from"] == "song/stems/vocals.wav" and "order sung --shots s03" in res["command"]
        assert json.loads(out.with_suffix(".json").read_text())["start"] == 7.792
        res = song.cmd_slice(Args(film=f, shot="s04", stem="mix"))
        with wave.open(str(folder / "song" / "slices" / "s04.wav"), "rb") as w:
            assert w.getnframes() == 101 * 2000, w.getnframes()
        assert res["result"]["end_frame"] == 384 and res["result"]["first_word"]["w"] == "of"
        assert res["result"]["first_word"]["at"] == -0.292 and "inside the word" in res["line"], res["line"]
        res = song.cmd_slice(Args(film=f, shot="s01", stem="mix"))
        assert res["result"]["start_frame"] == 0 and res["result"]["frames"] == 101 and "kind" in res["line"]
        try:
            song.cmd_slice(Args(film=f, shot="s02", stem="drums"))
            raise AssertionError("a missing stem must be named")
        except Problem as exc:
            assert "drums" in str(exc)

        # 5b. slice --from a voice line: the same handles and length, the line from the shot's first frame on
        voice = folder / "voice" / "l01.wav"
        fixtures.ffmpeg("-f", "lavfi", "-i", "sine=f=440:d=1.5:sample_rate=44100", "-ac", "1", voice)
        data = film.load(folder)
        data["lines"] = [{"id": "l01", "line": "Stand down.", "shot": "s04", "file": "voice/l01.wav"}]
        film.save(folder, data)
        res = song.cmd_slice(Args(film=f, shot="s04"))  # from the vocal: it says the line's take is there
        assert res["command"] == f"si01.py slice s04 --from voice/l01.wav --film {folder}", res["command"]
        res = song.cmd_slice(Args(film=f, shot="s04", source="voice/l01.wav"))
        r = res["result"]
        out = folder / "song" / "slices" / "s04.wav"
        with wave.open(str(out), "rb") as w:
            assert (w.getframerate(), w.getnchannels(), w.getnframes()) == (48000, 2, 101 * 2000), w.getnframes()
            pcm = array.array("h")
            pcm.frombytes(w.readframes(w.getnframes()))
        onset = next(i for i, v in enumerate(pcm) if abs(v) > 1000) // 2
        assert max(abs(v) for v in pcm[:2 * 10000]) == 0 and 10000 <= onset < 10050, onset  # 5 frames at 24 fps
        assert (r["start"], r["end"], r["lead_frames"], r["tail_frames"], r["samples"]) == (11.792, 16.0, 5, 0, 202000), r
        assert r["from"] == "voice/l01.wav" and r["line"] == "l01" and r["laid_at"] == 12.0 and r["first_word"] is None
        assert r["source_seconds"] == 1.5 and r["left_out"] == 0.0, r
        assert abs(r["sound"]["from"]) <= 0.02 and abs(r["sound"]["to"] - 1.5) <= 0.02, r["sound"]
        assert json.loads(out.with_suffix(".json").read_text())["laid_at"] == 12.0
        assert "order talk --shots s04" in res["command"] and "first frame" in res["line"], res
        # a line longer than the slice: what did not fit is said; one heard past its shot's end, too
        long_line = base / "long line.wav"
        fixtures.ffmpeg("-f", "lavfi", "-i", "sine=f=330:d=6", long_line)
        res = song.cmd_slice(Args(film=f, shot="s04", source=str(long_line)))
        assert res["result"]["left_out"] == 2.0 and "left out" in res["line"], (res["result"], res["line"])
        with wave.open(str(out), "rb") as w:
            assert w.getnframes() == 101 * 2000
        res = song.cmd_slice(Args(film=f, shot="s03", source=str(long_line)))
        assert res["result"]["frames"] == 106 and "after the shot ends" in res["line"], res["line"]
        for bad, words in (("voice/missing.wav", "does not exist"), ("stills/s01.png", "no sound")):
            try:
                song.cmd_slice(Args(film=f, shot="s04", source=bad))
                raise AssertionError(f"slice --from {bad} must be refused")
            except Problem as exc:
                assert words in str(exc), str(exc)
        assert "—" not in res["line"]

        # 6. a fix in song/words.txt: the next map with no --from takes it
        path = folder / "song" / "words.txt"
        text = path.read_text(encoding="utf-8")
        path.write_text(text.replace("0:09.000  world", "0:09.100  world"), encoding="utf-8")
        res = song.cmd_map(Args(film=f))
        m = read_map(folder)
        assert m["source"] == "manual" and m["words"][1]["start"] == 9.1, m["words"][1]
        assert abs(m["words"][1]["end"] - 9.45) < 0.002 and m["made"]["from"]["beats"] == "suno"
        # a fix made by hand is kept aside, never lost, when another source rewrites the list
        path.write_text(path.read_text(encoding="utf-8").replace("0:09.500  I", "0:09.550  I"), encoding="utf-8")
        res = song.cmd_map(Args(film=f, source="suno", dir=str(suno)))
        kept = folder / "song" / "words.edited.txt"
        assert kept.exists() and "0:09.550  I" in kept.read_text(encoding="utf-8") and "words.edited.txt" in res["line"]
        assert read_map(folder)["words"][2]["start"] == 9.5

        # 7. the default source: Suno's files in song/suno, then nothing new, then nothing at all
        shutil.copytree(suno, folder / "song" / "suno")
        assert song.cmd_map(Args(film=f))["result"]["source"] == "suno"
        shutil.rmtree(folder / "song" / "suno")
        res = song.cmd_map(Args(film=f))
        assert res["result"]["source"] == "suno" and "keeps its words" in res["line"], res["line"]
        song.whisper_ready = lambda: False
        (folder / "song" / "map.json").unlink()
        res = song.cmd_map(Args(film=f))
        m = read_map(folder)
        assert m["source"] == "grid" and abs(m["bpm"] - 120) <= 2 and song.validate(m) == [], song.validate(m)
        # no word source, but a lyric sheet: its words go in as guesses, over where the vocal stem is heard
        assert [w["w"] for w in m["words"]] == WORDS and all(w.get("guess") for w in m["words"]), m["words"]
        assert m["made"]["from"]["words"] == "sheet" and res["result"]["guessed"] is True, m["made"]
        assert all(r[-1] == "?" for r in rows_of(folder)) and len(rows_of(folder)) == len(WORDS), rows_of(folder)
        assert "are guesses in song/words.txt" in res["line"] and "si01.py map --from manual --file song/words.txt" \
            in res["line"], res["line"]
        assert "No word source gave times yet" in (folder / "song" / "words.txt").read_text(encoding="utf-8")

        # 8. faster-whisper: a plain message when it is missing; its words matched to the sheet when present
        try:
            song.cmd_map(Args(film=f, source="whisper"))
            raise AssertionError("whisper without faster-whisper must say how to install it")
        except Problem as exc:
            assert "pip install faster-whisper" in str(exc)
        song.whisper_ready = real_ready
        fake = types.ModuleType("faster_whisper")

        heard_files = []

        class WhisperModel:
            def __init__(self, *a, **k):
                pass

            def transcribe(self, audio, *a, **k):
                heard_files.append(audio)
                said = ["Hello,", "world", "I", "saw", "the", "worse", "of", "you", "yeah"]
                words = [types.SimpleNamespace(word=" " + w, start=2.0 + 0.5 * i, end=2.3 + 0.5 * i, probability=0.9)
                         for i, w in enumerate(said)]
                return iter([types.SimpleNamespace(words=words)]), None

        fake.WhisperModel = WhisperModel
        had = sys.modules.get("faster_whisper")
        sys.modules["faster_whisper"] = fake
        try:
            res = song.cmd_map(Args(film=f, source="whisper"))
        finally:
            if had is None:
                sys.modules.pop("faster_whisper", None)
            else:
                sys.modules["faster_whisper"] = had
        m = read_map(folder)
        assert m["source"] == "whisper" and [w["w"] for w in m["words"]] == WORDS, m["words"]
        assert m["made"]["sheet"]["matched"] == 8 and m["made"]["sheet"]["extra"] == 1 and song.validate(m) == []
        # --from whisper hears the vocal stem when song/stems/vocals.wav is there, and says so
        assert heard_files == [str(folder / "song" / "stems" / "vocals.wav")], heard_files
        assert "the vocal stem, song/stems/vocals.wav" in res["line"], res["line"]

        # 9. other files a person brings: our own map, an LRC file
        own = base / "own-map.json"
        own.write_text(json.dumps(fixtures.song_map()), encoding="utf-8")
        song.cmd_map(Args(film=f, source="manual", file=str(own)))
        m = read_map(folder)
        assert song.validate(m) == [] and m["words"][0]["start"] == 1.0 and len(m["beats"]) == 32
        assert [s["name"] for s in m["sections"]] == ["verse 1", "chorus"]
        lrc = base / "song.lrc"
        lrc.write_text("[ti:test]\n[00:03.00]hello world I saw\n[00:05.00]the worst of you\n[00:09.00]\n", encoding="utf-8")
        song.cmd_map(Args(film=f, source="manual", file=str(lrc)))
        m = read_map(folder)
        assert song.validate(m) == [] and m["words"][0]["start"] == 3.0 and m["words"][4]["start"] == 5.0
        assert all(w.get("guess") for w in m["words"]) and len(m["lines"]) == 1

        # every word the person reads is plain: no em dashes in what the commands print
        assert "\u2014" not in res["line"]

        # 10. map --pictures: a picture per sung line over the vocal stem, a red line where each timed word starts and
        # brass dashes for a guess, and song/map.html with them all; a line gone takes its picture with it
        pictures(folder, own, lrc)
    finally:
        song._elevenlabs_request, song.whisper_ready = real_request, real_ready
        for k, v in keep_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        fixtures.cleanup(base)
    stems()
    guesses()
    whisper_offline()
    words_before_beats()
    bars_hint()
    heard_without_sheet()


def guesses():
    """No word source, but a lyric sheet (saved as UTF-16 by Windows PowerShell): every sheet word goes in as a guess,
    each line over a stretch where the vocal stem is heard; the sections follow the sheet's tags; the pictures, plan and
    where take the guesses as guesses; a word source then times them for real."""
    from si01kit import film, song

    folder = fixtures.film("guess-test", shots=4)
    keep_cfg = os.environ.get("XDG_CONFIG_HOME")
    os.environ["XDG_CONFIG_HOME"] = str(folder.parent / "config")
    real_ready = song.whisper_ready
    try:
        f = str(folder)
        sheet = "[Verse]\nhello world I saw\nthe worst of you\n[Chorus]\nhold the line\nhold the line\n"
        (folder / "song" / "lyrics.txt").write_bytes(sheet.replace("\n", "\r\n").encode("utf-16"))  # with its BOM
        assert song.read_sheet(folder / "song" / "lyrics.txt")["lines"][0]["text"] == "hello world I saw"
        # the vocal: heard from 1.0 to 5.0 s and from 9.0 to 13.0 s, silent between
        stem = folder / "song" / "stems" / "vocals.wav"
        fixtures.ffmpeg("-f", "lavfi", "-i", f"aevalsrc='0.5*sin(2*PI*330*t)*(between(t,1,5)+between(t,9,13))'"
                        f":s=48000:d={fixtures.SONG_SECONDS}", "-ac", "2", stem)
        stretches = song._sung_stretches(stem, fixtures.SONG_SECONDS)
        assert len(stretches) == 2 and abs(stretches[0][0] - 1.0) <= 0.06 and abs(stretches[1][1] - 13.0) <= 0.06, \
            stretches
        (folder / "song" / "map.json").unlink()
        song.whisper_ready = lambda: False
        res = song.cmd_map(Args(film=f, source="grid", bpm=120.0, pictures=True))
        m = read_map(folder)
        assert song.validate(m) == [], song.validate(m)
        assert m["source"] == "grid" and m["made"]["from"]["words"] == "sheet" and len(m["words"]) == 14, m["made"]
        assert all(w["guess"] for w in m["words"]) and len(m["lines"]) == 4, m["lines"]
        first, second = m["lines"][:2], m["lines"][2:]
        assert all(0.95 <= ln["start"] and ln["end"] <= 5.05 for ln in first), m["lines"]  # the verse, sung first
        assert all(8.95 <= ln["start"] and ln["end"] <= 13.05 for ln in second), m["lines"]  # the chorus, after
        assert [s["name"] for s in m["sections"] if s["name"]] == ["verse", "chorus"], m["sections"]
        assert "No sections were found" not in res["line"] and "put [Verse]" not in res["line"], res["line"]
        assert "where the vocal stem is heard" in res["line"] and "are guesses" in res["line"], res["line"]
        pics = res["result"]["pictures"]
        assert pics["guessed"] == [1, 2, 3, 4] and len(pics["pictures"]) == 4, pics
        assert "guessed from the lyric sheet" in (folder / "song" / "map.html").read_text(encoding="utf-8")
        st = next(s for s in film.stages(folder, film.load(folder)) if s["name"] == "song map")
        assert st["done"] and "guessed from the lyric sheet" in st["detail"], st
        plan = film.cmd_plan(Args(film=f, shots=4, length=None, replace=True, kind="shot"))
        assert "word times are guesses" in plan["line"], plan["line"]
        # a map run again with no source makes the guesses again; a word source replaces them
        res = song.cmd_map(Args(film=f))
        assert read_map(folder)["made"]["from"]["words"] == "sheet" and "keeps its words" not in res["line"], res["line"]
        own = folder.parent / "own.txt"
        own.write_text("1.0 hello\n1.5 world\n2.0 I\n2.5 saw\n3.0 the\n3.5 worst\n4.0 of\n4.5 you\n9.0 hold\n9.5 the\n"
                       "10.0 line\n11.0 hold\n11.5 the\n12.0 line\n", encoding="utf-8")
        song.cmd_map(Args(film=f, source="manual", file=str(own)))
        m = read_map(folder)
        assert m["made"]["from"]["words"] == "manual" and not any(w.get("guess") for w in m["words"]), m["words"]
        assert m["words"][0]["start"] == 1.0 and song.validate(m) == []
    finally:
        song.whisper_ready = real_ready
        if keep_cfg is None:
            os.environ.pop("XDG_CONFIG_HOME", None)
        else:
            os.environ["XDG_CONFIG_HOME"] = keep_cfg
        fixtures.cleanup(folder.parent)
    # the guess itself: every line in order, every word inside its line, and a repeated line kept apart
    sheet = {"lines": [{"text": "a b", "words": ["a", "b"]}, {"text": "la la", "words": ["la", "la"]},
                       {"text": "la la", "words": ["la", "la"]}], "tokens": [1], "tags": []}
    got = song.guess_from_sheet(sheet, [(2.0, 4.0), (6.0, 6.5)], 10.0)
    assert [ln["text"] for ln in got["lines"]] == ["a b", "la la", "la la"] and sorted(got["spans"]) == [0, 1, 2], got
    starts = [w["start"] for w in got["words"]]
    assert starts == sorted(starts) and all(w["guess"] for w in got["words"]), got["words"]
    assert all(2.0 <= w["start"] <= w["end"] <= 6.5 for w in got["words"]), got["words"]


def whisper_offline():
    """faster-whisper loads its model from this computer with nothing reaching the network; only when it is not here
    is it downloaded, and the map says so. A failure to download is a plain sentence."""
    from si01kit import song
    from si01kit.out import Problem

    asked = []

    class WhisperModel:
        def __init__(self, name, **kw):
            asked.append(kw.get("local_files_only", False))
            if kw.get("local_files_only") and not here:
                raise FileNotFoundError("Cannot find an appropriate cached snapshot folder for the specified revision")

        def transcribe(self, audio, *a, **k):
            words = [types.SimpleNamespace(word=" hello", start=1.0, end=1.3)]
            return iter([types.SimpleNamespace(words=words)]), None

    fake = types.ModuleType("faster_whisper")
    fake.WhisperModel = WhisperModel
    had = sys.modules.get("faster_whisper")
    sys.modules["faster_whisper"] = fake
    try:
        here = True
        said = []
        assert [w["w"] for w in song._whisper_words(Path("x.wav"), said)] == ["hello"] and asked == [True], asked
        assert said == [], said
        here, asked[:] = False, []
        song._whisper_words(Path("x.wav"), said)
        assert asked == [True, False] and "downloaded its model" in said[0], (asked, said)

        class Offline(WhisperModel):
            def __init__(self, name, **kw):
                raise OSError("We couldn't connect to 'https://huggingface.co' to load the files, and couldn't find "
                              "them in the cached files. Check your internet connection.")

        fake.WhisperModel = Offline
        try:
            song._whisper_words(Path("x.wav"))
            raise AssertionError("a model that cannot be fetched must be said plainly")
        except Problem as exc:
            assert "could not download its model" in str(exc) and "huggingface.co" not in str(exc), str(exc)

        class Unreadable(WhisperModel):
            def transcribe(self, audio, *a, **k):
                raise PermissionError(13, "Permission denied", audio)

        fake.WhisperModel, here = Unreadable, True
        for hear, want, not_want in ((True, "si01.py hear again", "--from"), (False, "Run the map again", "hear again")):
            try:
                song._whisper_words(Path("x.wav"), hear=hear)
                raise AssertionError("a file faster-whisper cannot read must be said plainly")
            except Problem as exc:  # hear's failure names hear, never the map's sources
                assert want in str(exc) and not_want not in str(exc), (hear, str(exc))
    finally:
        if had is None:
            sys.modules.pop("faster_whisper", None)
        else:
            sys.modules["faster_whisper"] = had


def words_before_beats():
    """A song with no beat to find stops map before a billed ElevenLabs alignment, not after it (its words would be
    lost with the unwritten map). After faster-whisper gives no times the map does not send the person back to it,
    and the Suno hint comes for Suno's MCP server as for the app."""
    from si01kit import song
    from si01kit.out import Problem

    folder = fixtures.film("words-first", shots=4)
    real = song._elevenlabs_request, song.whisper_ready, song._profile_hints
    had = sys.modules.get("faster_whisper")
    sent = []
    try:
        f = str(folder)
        (folder / "song" / "map.json").unlink()
        fixtures.ffmpeg("-f", "lavfi", "-i", f"sine=f=440:d={fixtures.SONG_SECONDS}", "-ar", "48000", "-ac", "2",
                        "-c:a", "pcm_s16le", folder / "song" / "song.wav")
        song._elevenlabs_request = lambda upload, text: sent.append(text) or elevenlabs_answer()
        try:
            song.cmd_map(Args(film=f, source="elevenlabs"))
            raise AssertionError("a song with no steady beat must stop the map")
        except Problem as exc:
            assert "No steady beat" in str(exc) and not sent, (str(exc), sent)

        class Deaf:
            def __init__(self, name, **kw):
                pass

            def transcribe(self, audio, *a, **k):
                return iter([]), None

        fake = types.ModuleType("faster_whisper")
        fake.WhisperModel = Deaf
        sys.modules["faster_whisper"] = fake
        song.whisper_ready = lambda: True
        res = song.cmd_map(Args(film=f, source="whisper", bpm=120.0))
        assert "map --from whisper" not in res["line"] and "Another word source" in res["line"], res["line"]
        song._profile_hints = lambda: (set(), {"suno-mcp"})
        res = song.cmd_map(Args(film=f, bpm=120.0))
        assert "Suno's lyric alignment" in res["line"], res["line"]
    finally:
        song._elevenlabs_request, song.whisper_ready, song._profile_hints = real
        if had is None:
            sys.modules.pop("faster_whisper", None)
        else:
            sys.modules["faster_whisper"] = had
        fixtures.cleanup(folder.parent)


def bars_hint():
    """map --from grid --bpm N with no --offset: when the beats with the strongest onsets would start the bars
    elsewhere than where the sound changes most, the map says so and gives the command for the other start."""
    from si01kit import song

    folder = fixtures.film("bars-test", shots=4)
    real = song.downbeats_estimate, song.downbeats_by_strength
    keep_cfg = os.environ.get("XDG_CONFIG_HOME")
    os.environ["XDG_CONFIG_HOME"] = str(folder.parent / "config")
    try:
        song.downbeats_estimate = lambda path, times, low, per_bar=4: times[1::per_bar]
        song.downbeats_by_strength = lambda times, low, per_bar=4: times[0::per_bar]
        res = song.cmd_map(Args(film=str(folder), source="grid", bpm=120.0))
        first = read_map(folder)["beats"][0]
        assert f"--offset {first:.3f}" in res["line"] and "strongest beats would start them" in res["line"], res["line"]
        song.downbeats_estimate = lambda path, times, low, per_bar=4: times[0::per_bar]  # the two agree: no word
        res = song.cmd_map(Args(film=str(folder), source="grid", bpm=120.0))
        assert "strongest beats" not in res["line"], res["line"]
    finally:
        song.downbeats_estimate, song.downbeats_by_strength = real
        if keep_cfg is None:
            os.environ.pop("XDG_CONFIG_HOME", None)
        else:
            os.environ["XDG_CONFIG_HOME"] = keep_cfg
        fixtures.cleanup(folder.parent)


SIGNAL, BRASS = bytes.fromhex("ff4d5e"), bytes.fromhex("c4956b")  # a timed word's mark, a guess's


def rgb_pixels(path: Path) -> tuple:
    """(width, height, the picture's pixels as RGB bytes)."""
    from si01kit import media
    info = media.info(path)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout
    return info["width"], info["height"], raw


def count(raw: bytes, colour: bytes) -> int:
    return sum(1 for i in range(0, len(raw), 3) if raw[i:i + 3] == colour)


def pictures(folder: Path, own: Path, lrc: Path) -> None:
    import math
    import re
    import si01
    from si01kit import film, song

    f = str(folder)
    assert si01.parser().parse_args(["map", "--pictures"]).pictures is True
    sheet = folder / "song" / "lyrics.txt"
    one_line = sheet.read_text(encoding="utf-8")
    sheet.write_text("hello world I saw\nthe worst of you\n", encoding="utf-8")
    res = song.cmd_map(Args(film=f, source="manual", file=str(own), pictures=True))
    pics = res["result"]["pictures"]
    assert pics["pictures"] == ["song/map/01.png", "song/map/02.png"] and pics["html"] == "song/map.html", pics
    assert pics["audio"] == "song/stems/vocals.wav" and pics["guessed"] == [], pics
    assert "song/map.html" in res["line"] and "red line where each word starts" in res["line"], res["line"]
    for rel in pics["pictures"] + [pics["html"]]:
        assert str(folder / rel) in res["files"], (rel, res["files"])
    w, h, raw = rgb_pixels(folder / "song" / "map" / "01.png")
    assert w == song.PIC_W and h > song.PIC_HEAD + song.PIC_WAVE, (w, h)
    # "hello" starts at 1.0 s; the line runs 1.0 to 2.9 s, so the picture shows 0.6 to 3.3 s: its red line stands
    # in the column whose stretch of sound holds 1.0 s, from the top of the waveform to its foot
    span = song.PIC_W - 2 * song.PIC_SIDE
    x = song.PIC_SIDE + math.floor((1.0 - 0.6) / (3.3 - 0.6) * span)
    wave_top = h - (song.PIC_RULER + song.PIC_BAR + 3 + song.PIC_WAVE)
    for y in (wave_top + 2, wave_top + song.PIC_WAVE // 2 + 40, wave_top + song.PIC_WAVE - 2):
        assert raw[(y * w + x) * 3:(y * w + x) * 3 + 3] == SIGNAL, (x, y)
    assert count(raw, SIGNAL) > 4 * song.PIC_WAVE * 2, "four timed words, four red lines"
    assert pics["quiet"] == [], "the vocal stem sounds under every word"
    crimson = count(raw, bytes.fromhex("a32433"))
    # the vocal stem silent from 2.45 to 3.0 s: "saw" (2.5 s) starts in silence, so it is named and boxed in red
    stem = folder / "song" / "stems" / "vocals.wav"
    hushed = stem.with_name("hushed.wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(stem), "-af", "volume=enable='between(t,2.45,3.0)':volume=0",
                    "-c:a", "pcm_s16le", str(hushed)], check=True)
    os.replace(hushed, stem)
    res = song.cmd_map(Args(film=f, source="manual", file=str(own), pictures=True))
    assert res["result"]["pictures"]["quiet"] == [{"line": 1, "w": "saw", "start": 2.5}], res["result"]["pictures"]
    assert 'line 1 "saw" at 0:02.50' in res["line"], res["line"]
    _, _, raw = rgb_pixels(folder / "song" / "map" / "01.png")
    assert count(raw, bytes.fromhex("a32433")) > crimson + 500, "its label sits in a red box"
    assert "Words that start where the vocal is silent" in (folder / "song" / "map.html").read_text(encoding="utf-8")
    page = (folder / "song" / "map.html").read_text(encoding="utf-8")
    assert 'src="map/01.png"' in page and 'src="map/02.png"' in page and "hello world I saw" in page
    assert "<script" not in page and not re.search(r'(?:src|href)="(?:https?:)?//', page), "no network"
    assert "si01.py map --from manual --file song/words.txt --pictures" in page
    # an LRC file times its lines only, so every word is a guess: brass dashes, no red line
    res = song.cmd_map(Args(film=f, source="manual", file=str(lrc), pictures=True))
    assert res["result"]["pictures"]["guessed"] == [1, 2] and "lines with guesses: 1, 2" in res["line"], res["line"]
    _, _, raw = rgb_pixels(folder / "song" / "map" / "01.png")
    assert count(raw, SIGNAL) == 0 and count(raw, BRASS) > 100
    assert "Lines with guesses, to check first" in (folder / "song" / "map.html").read_text(encoding="utf-8")
    # the sheet back to one line: the second line's picture goes
    sheet.write_text(one_line, encoding="utf-8")
    res = song.cmd_map(Args(film=f, source="manual", file=str(own), pictures=True))
    assert res["result"]["pictures"]["pictures"] == ["song/map/01.png"], res["result"]["pictures"]
    assert sorted(p.name for p in (folder / "song" / "map").iterdir()) == ["01.png"]
    # a map with no sung words draws nothing and leaves no old picture behind
    drawn = song.map_pictures(folder, film.load(folder), {"lines": [], "words": []})
    assert drawn["pictures"] == [] and "no sung words" in drawn["said"], drawn
    assert not list((folder / "song" / "map").iterdir()) and not (folder / "song" / "map.html").exists()
    # without --pictures the map says how to get them
    res = song.cmd_map(Args(film=f, source="manual", file=str(own)))
    assert "si01.py map --pictures" in res["line"] and "pictures" not in res["result"], res["line"]
    assert chr(0x2014) not in res["line"]


def stems():
    """si01.py stems: Demucs's two-stem split saved as 48 kHz stereo the length of the song, or the other ways when
    Demucs is not installed. The real Demucs never runs here: its first run downloads its model."""
    from si01kit import film, song
    from si01kit.out import Problem

    folder = fixtures.film("stems-test", shots=4)
    real_ready, real_demucs, real_run = song.demucs_ready, song._demucs, song.subprocess.run
    real_cached = song._demucs_cached
    try:
        f = str(folder)
        smap = folder / "song" / "map.json"
        kept_map = smap.read_text(encoding="utf-8")
        smap.unlink()

        def map_stage():
            return next(s for s in film.stages(folder, film.load(folder)) if s["name"] == "song map")

        assert map_stage()["command"] == f"si01.py stems --film {folder}", map_stage()
        song.demucs_ready = lambda: False
        res = song.cmd_stems(Args(film=f))
        assert res["result"]["made"] is False and res["command"] == f"si01.py map --film {folder}", res
        for words in ("Demucs is not installed", "Suno's tools", "si01.py map --from suno", "song/stems/vocals.wav",
                      "48 kHz stereo"):
            assert words in res["line"], (words, res["line"])
        # no stem is written, only the record that stems ran: where goes on to the map from the full mix, never back
        # to stems, while Demucs stays missing
        assert [p.name for p in (folder / "song" / "stems").iterdir()] == ["split.json"], "only the record"
        rec = json.loads((folder / "song" / "stems" / "split.json").read_text(encoding="utf-8"))
        assert rec["made"] is False and rec["demucs"] is False and "not installed" in rec["why"], rec
        st = map_stage()
        assert st["command"] == f"si01.py map --film {folder}" and "full mix" in st["detail"], st
        song.demucs_ready = lambda: True  # installed since: the split is worth trying again
        assert map_stage()["command"] == f"si01.py stems --film {folder}", map_stage()

        # Demucs installed but failing (its model cannot be fetched here): a plain message, the record, and where
        # goes on to the map
        def failing(src, out_dir):
            raise song._plain_failure(b'Traceback (most recent call last):\n  File "/x/urllib/request.py", line 1322,'
                                      b' in do_open\n    raise URLError(err)\nurllib.error.URLError: <urlopen error '
                                      b'[Errno 111] Connection refused>\n', 1)

        song._demucs = failing
        try:
            song.cmd_stems(Args(film=f))
            raise AssertionError("a failed split must say so")
        except Problem as exc:
            text = str(exc)
            assert "could not download its model" in text and f"si01.py map --film {folder}" in text, text
            assert 'File "' not in text and "Traceback" not in text and "raise " not in text, text
        rec = json.loads((folder / "song" / "stems" / "split.json").read_text(encoding="utf-8"))
        assert rec["made"] is False and rec["demucs"] is True and "could not download" in rec["why"], rec
        assert map_stage()["command"] == f"si01.py map --film {folder}", map_stage()
        assert not [p for p in (folder / "song" / "stems").iterdir() if p.name.startswith(".si01-split-")]
        smap.write_text(kept_map, encoding="utf-8")

        sent = []

        def fake_demucs(src, out_dir):  # what Demucs writes: 44.1 kHz files in a folder per model and track
            sent.append((src, out_dir))
            d = out_dir / "htdemucs" / src.stem
            d.mkdir(parents=True)
            fixtures.ffmpeg("-f", "lavfi", "-i", "sine=f=330:d=15.9:sample_rate=44100", "-ac", "1", d / "vocals.wav")
            fixtures.ffmpeg("-f", "lavfi", "-i", "sine=f=110:d=16.2:sample_rate=44100", "-ac", "2", d / "no_vocals.wav")

        song.demucs_ready, song._demucs = (lambda: True), fake_demucs
        song._demucs_cached = lambda: True
        res = song.cmd_stems(Args(film=f))
        r = res["result"]
        assert r["made"] is True and r["stems"] == ["song/stems/vocals.wav", "song/stems/no_vocals.wav"], r
        assert sent and sent[0][0] == (folder / "song" / "song.wav").resolve(), sent
        song_samples = 48000 * int(fixtures.SONG_SECONDS)
        for name in ("vocals", "no_vocals"):
            with wave.open(str(folder / "song" / "stems" / f"{name}.wav"), "rb") as w:
                assert (w.getframerate(), w.getnchannels(), w.getnframes()) == (48000, 2, song_samples), name
        # the record of the failed tries goes with the stem made
        assert sorted(p.name for p in (folder / "song" / "stems").iterdir()) == ["no_vocals.wav", "vocals.wav"]
        assert "downloaded its model" not in res["line"], res["line"]
        assert r["vocal_heard"] > 0.9 and "48 kHz stereo" in res["line"] and res["command"], res
        assert song.stem_file(folder, "vocals") == folder / "song" / "stems" / "vocals.wav"
        assert "Split the song with Demucs" in (folder / "notes.md").read_text(encoding="utf-8")
        try:
            song.cmd_stems(Args(film=f))
            raise AssertionError("stems must not write over the stems that are there")
        except Problem as exc:
            assert "are there already" in str(exc) and "set-aside/" in str(exc), str(exc)
        # where: with a vocal stem and no map, the map is next
        (folder / "song" / "map.json").unlink()
        st = next(s for s in film.stages(folder, film.load(folder)) if s["name"] == "song map")
        assert st["command"] == f"si01.py map --film {folder}", st

        # Demucs's own command: a two-stem split on the CPU, run from its own folder; a failure is a plain message
        calls = []

        def fake_run(cmd, **kw):
            calls.append((cmd, kw))
            return subprocess.CompletedProcess(cmd, 1 if len(calls) > 1 else 0, b"",
                                               b"  5%|##  | 1/20\nRuntimeError: out of memory\n")

        song.subprocess.run = fake_run
        out = fixtures.workdir("demucs-cmd")
        try:
            real_demucs(folder / "song" / "song.wav", out)
            cmd, kw = calls[0]
            assert cmd[0] == sys.executable and cmd[cmd.index("-m") + 1] == "demucs", cmd
            assert cmd[-6:] == ["--two-stems=vocals", "-d", "cpu", "-o", str(out), str(folder / "song" / "song.wav")]
            assert ("-I" in cmd) == bool(sys.flags.isolated) and kw["cwd"] == str(out), (cmd, kw)
            # its model is on this computer (song._demucs_cached says so here): nothing may reach the network
            assert kw["env"].get("HF_HUB_OFFLINE") == "1" and kw["env"].get("TRANSFORMERS_OFFLINE") == "1", kw["env"]
            try:
                real_demucs(folder / "song" / "song.wav", out)
                raise AssertionError("a failed split must be a plain message")
            except Problem as exc:
                assert "Demucs failed: RuntimeError: out of memory" in str(exc) and "%|" not in str(exc), str(exc)
            # without its model here, the hub is not told to stay offline: the first run downloads it
            song._demucs_cached = lambda: False
            calls.clear()
            real_demucs(folder / "song" / "song.wav", out)
            assert "HF_HUB_OFFLINE" not in calls[0][1]["env"] or os.environ.get("HF_HUB_OFFLINE"), calls[0][1]["env"]
        finally:
            song.subprocess.run = real_run
            fixtures.cleanup(out)
        # Demucs's own error output, read as plain sentences: the traceback left out, a download that failed said so
        said = song._plain_failure(b'Traceback (most recent call last):\n  File "/usr/lib/x.py", line 3, in <module>\n'
                                   b'    main()\n  File "/usr/lib/y.py", line 9, in main\n    raise ValueError("bad")\n'
                                   b'ValueError: the song has no audio stream\n', 1)
        assert str(said) == "Demucs failed: ValueError: the song has no audio stream.", str(said)
        said = song._plain_failure(b"ssl.SSLCertVerificationError: [SSL: CERTIFICATE_VERIFY_FAILED] certificate "
                                   b"verify failed: unable to get local issuer certificate\n", 1)
        assert "Install Certificates.command" in str(said) and "SSL" not in str(said), str(said)
        assert str(song._plain_failure(b"", 3)) == "Demucs failed: exit code 3.", str(song._plain_failure(b"", 3))
        # where Demucs 4.1 keeps its model (the Hugging Face cache) and where earlier versions do (PyTorch's hub)
        cache = fixtures.workdir("demucs-cache")
        keep_env = {k: os.environ.get(k) for k in ("HF_HUB_CACHE", "HUGGINGFACE_HUB_CACHE", "HF_HOME", "TORCH_HOME",
                                                   "XDG_CACHE_HOME")}
        try:
            for k in keep_env:
                os.environ.pop(k, None)
            os.environ["XDG_CACHE_HOME"] = str(cache)
            assert real_cached() is False
            snap = cache / "huggingface" / "hub" / "models--adefossez--HTDemucs" / "snapshots" / "abc"
            snap.mkdir(parents=True)
            (snap / "htdemucs.yaml").write_text("models: ['955717e8']\n", encoding="utf-8")
            assert real_cached() is False, "the yaml alone is not the model"
            (snap / "955717e8.safetensors").write_bytes(b"x")
            assert real_cached() is True
            shutil.rmtree(cache / "huggingface")
            hub = cache / "torch" / "hub" / "checkpoints"
            hub.mkdir(parents=True)
            (hub / "955717e8-8726e21a.th").write_bytes(b"x")
            assert real_cached() is True
        finally:
            for k, v in keep_env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
            fixtures.cleanup(cache)

        # the command line
        import si01
        assert si01.parser().parse_args(["stems", "--film", f]).cmd == "stems"
    finally:
        song.demucs_ready, song._demucs, song.subprocess.run = real_ready, real_demucs, real_run
        song._demucs_cached = real_cached
        fixtures.cleanup(folder.parent)


def fixtures_info(path: Path) -> tuple:
    with wave.open(str(path), "rb") as w:
        return w.getframerate(), w.getnchannels()


def heard_without_sheet():
    """No lyric sheet: where never stops for one while faster-whisper can hear the words; the map hears them, leaves
    out what it heard where nobody sings in the vocal stem, and writes the lyric sheet from the rest; the map run
    again after a fix keeps the heard times and matches them to the fixed sheet, with no second listen."""
    from si01kit import film, song
    from si01kit.out import Problem

    folder = fixtures.film("heard-test", shots=4)
    keep_cfg = os.environ.get("XDG_CONFIG_HOME")
    os.environ["XDG_CONFIG_HOME"] = str(folder.parent / "config")
    real_ready = song.whisper_ready
    had = sys.modules.get("faster_whisper")
    heard_files = []
    try:
        sheet = folder / "song" / "lyrics.txt"
        for p in (sheet, folder / "song" / "map.json", folder / "song" / "words.txt"):
            if p.exists():
                p.unlink()
        data = film.load(folder)
        song.whisper_ready = lambda: False
        row = next(s for s in film.stages(folder, data) if s["name"] == "lyrics")
        assert not row["done"] and "pip install faster-whisper" in row["command"], row
        song.whisper_ready = lambda: True
        row = next(s for s in film.stages(folder, data) if s["name"] == "lyrics")
        assert row["done"] and "faster-whisper" in row["detail"], row

        stems = folder / "song" / "stems"  # sung from 2 to 6 s and from 9 to 13 s, silent between and after
        stems.mkdir(parents=True, exist_ok=True)
        fixtures.ffmpeg("-f", "lavfi", "-i",
                        "aevalsrc='if(between(t,2,6)+between(t,9,13),0.5*sin(2*PI*330*t),0)':s=44100:d=16",
                        "-ac", "1", stems / "vocals.wav")

        class WhisperModel:
            def __init__(self, *a, **k):
                pass

            def transcribe(self, audio, *a, **k):
                heard_files.append(audio)
                said = [("Hello", 2.2), ("world", 2.7), ("I", 3.2), ("saw", 3.5), ("the", 3.9), ("worse", 4.2),
                        ("of", 4.6), ("you", 5.0), ("thanks", 7.0), ("for", 7.3), ("watching", 7.6),
                        ("Never", 9.5), ("let", 10.0), ("go", 10.5)]
                words = [types.SimpleNamespace(word=" " + w, start=t, end=t + 0.3, probability=0.9) for w, t in said]
                return iter([types.SimpleNamespace(words=words)]), None

        fake = types.ModuleType("faster_whisper")
        fake.WhisperModel = WhisperModel
        sys.modules["faster_whisper"] = fake
        song.whisper_ready = real_ready  # it finds the stand-in module
        res = song.cmd_map(Args(film=str(folder)))
        m = read_map(folder)
        assert res["result"]["source"] == "whisper" and heard_files == [str(stems / "vocals.wav")], res["result"]
        assert [w["w"] for w in m["words"]] == ["Hello", "world", "I", "saw", "the", "worse", "of", "you", "Never",
                                               "let", "go"], m["words"]
        assert sheet.read_text(encoding="utf-8").splitlines() == ["Hello world I saw the worse of you",
                                                                 "Never let go"], sheet.read_text(encoding="utf-8")
        assert m["made"]["sheet"].get("written_from_heard") is True and song.validate(m) == [], m["made"]
        assert "3 heard words fell where nobody sings" in res["line"] and "now the lyric sheet" in res["line"], \
            res["line"]
        assert next(s for s in film.stages(folder, data) if s["name"] == "lyrics")["done"]

        # the person corrects a word: the map keeps the heard times and listens no more
        sheet.write_text("Hello world I saw the worst of you\nNever let go\n", encoding="utf-8")
        song.cmd_map(Args(film=str(folder)))
        m = read_map(folder)
        assert len(heard_files) == 1, heard_files
        assert [w["w"] for w in m["words"]][:8] == ["Hello", "world", "I", "saw", "the", "worst", "of", "you"], \
            m["words"]
        assert abs(m["words"][5]["start"] - 4.2) < 0.01 and not m["words"][5].get("guess"), m["words"][5]

        # si01.py hear: the words of a song with no film yet, as a lyric sheet (it hears the whole song, so nothing
        # is left out there; the film's map hears the vocal stem later)
        res = song.cmd_hear(Args(song=str(folder / "song" / "song.wav"), out=None))
        assert res["result"]["text"].splitlines() == ["Hello world I saw the worse of you", "thanks for watching",
                                                      "Never let go"], res["result"]
        assert "Never let go" in res["line"] and "read them against the song" in res["line"], res["line"]
        saved = folder.parent / "heard.txt"
        song.cmd_hear(Args(song=str(folder / "song" / "song.wav"), out=str(saved)))
        assert saved.read_text(encoding="utf-8").splitlines()[0] == "Hello world I saw the worse of you"
        song.whisper_ready = lambda: False
        try:
            song.cmd_hear(Args(song=str(folder / "song" / "song.wav"), out=None))
            raise AssertionError("hear without faster-whisper must say how to install it")
        except Problem as exc:
            assert "pip install faster-whisper" in str(exc), str(exc)
    finally:
        song.whisper_ready = real_ready
        if had is None:
            sys.modules.pop("faster_whisper", None)
        else:
            sys.modules["faster_whisper"] = had
        if keep_cfg is None:
            os.environ.pop("XDG_CONFIG_HOME", None)
        else:
            os.environ["XDG_CONFIG_HOME"] = keep_cfg
        fixtures.cleanup(folder.parent)
