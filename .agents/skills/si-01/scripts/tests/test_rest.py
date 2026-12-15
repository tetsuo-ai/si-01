"""The REST connectors, offline: the request each route builds from an order (from the providers' docs), the queue and
synchronous flows through a fake network, the refusals for what a service cannot do, and that no key is ever shown
or written. None of these routes has run for real, so TESTED must stay empty."""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path

import fixtures
from si01kit.adapters import rest
from si01kit.out import Problem

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64
MP4 = b"\x00\x00\x00\x18ftypmp42" + b"1" * 64


class Fake:
    """Answers like each provider's docs say it does, and records every call."""

    def __init__(self):
        self.calls = []

    def __call__(self, method, url, headers=None, body=None, timeout=120.0, tries=5, secret=None, once=False):
        self.calls.append({"method": method, "url": url, "headers": dict(headers or {}), "body": body, "once": once})
        b64 = base64.b64encode(PNG).decode()
        j = lambda d: (200, {"Content-Type": "application/json"}, json.dumps(d).encode())  # noqa: E731
        if url.startswith(rest.FAL_QUEUE):
            if method == "POST":
                app = "/".join(url[len(rest.FAL_QUEUE) + 1:].split("/")[:2])
                return j({"request_id": "fal-1", "status_url": f"{rest.FAL_QUEUE}/{app}/requests/fal-1/status",
                          "response_url": f"{rest.FAL_QUEUE}/{app}/requests/fal-1"})
            if url.endswith("/status"):
                return j({"status": "COMPLETED", "request_id": "fal-1"})
            return j({"video": {"url": "https://v3b.fal.media/files/b/x/take.mp4", "content_type": "video/mp4"}})
        if url.startswith(rest.REPLICATE):
            if method == "POST":
                return j({"id": "rep-1", "status": "starting"})
            return j({"id": "rep-1", "status": "succeeded", "output": "https://replicate.delivery/x/out"})
        if url.startswith("https://replicate.delivery/"):
            return 200, {"Content-Type": "image/png"}, PNG
        if url == f"{rest.OPENROUTER}/images":
            return j({"created": 1, "data": [{"b64_json": b64, "media_type": "image/png"}]})
        if url == f"{rest.OPENROUTER}/videos":
            return j({"id": "or-1", "polling_url": f"{rest.OPENROUTER}/videos/or-1", "status": "pending"})
        if url == f"{rest.OPENROUTER}/videos/or-1":
            return j({"id": "or-1", "status": "completed", "unsigned_urls": [f"{rest.OPENROUTER}/videos/or-1/content?index=0"]})
        if url.startswith(f"{rest.OPENROUTER}/videos/or-1/content"):
            return 200, {"Content-Type": "video/mp4"}, MP4
        if url.startswith(rest.OPENAI):
            return j({"created": 1, "data": [{"b64_json": b64}]})
        if url == f"{rest.GEMINI}/interactions":
            if body["response_format"]["type"] == "video":
                return j({"id": "v1_g", "status": "completed", "steps": [{"type": "model_output", "content": [
                    {"type": "video", "mime_type": "video/mp4",
                     "uri": f"{rest.GEMINI}/files/abc-1:download?alt=media"}]}]})
            return j({"id": "v1_i", "status": "completed", "steps": [
                {"type": "thought", "content": [{"type": "thought", "text": "..."}]},
                {"type": "model_output", "content": [{"type": "image", "mime_type": "image/png", "data": b64}]}]})
        if url == f"{rest.GEMINI}/files/abc-1":
            return j({"name": "files/abc-1", "state": "ACTIVE"})
        if url.startswith(f"{rest.GEMINI}/files/abc-1:download"):
            return 200, {"Content-Type": "video/mp4"}, MP4
        if url.startswith(f"{rest.XAI}/images/"):
            return j({"data": [{"b64_json": b64, "mime_type": "image/jpeg"}]})
        if url == f"{rest.XAI}/videos/generations":
            return j({"request_id": "x-1"})
        if url == f"{rest.XAI}/videos/x-1":
            return j({"status": "done", "video": {"url": "https://vidgen.x.ai/a/video.mp4", "duration": 8}})
        if url == f"{rest.ARK}/images/generations":
            return j({"model": body["model"], "created": 1, "data": [{"b64_json": b64, "size": "2816x1584",
                                                                      "output_format": "png"}]})
        if url == f"{rest.ARK}/contents/generations/tasks":
            return j({"id": "cgt-1"})
        if url == f"{rest.ARK}/contents/generations/tasks/cgt-1":
            return j({"id": "cgt-1", "status": "succeeded", "content": {"video_url": "https://ark.example/v.mp4"}})
        if url == f"{rest.MINIMAX}/v2/video_generation":
            return j({"task_id": "424010985738629"})
        if url == f"{rest.MINIMAX}/v2/query/video_generation/424010985738629":
            return j({"task": {"id": "424010985738629", "status": "succeeded", "content": {"url": "https://cdn.example/h3.mp4"}}})
        raise AssertionError(f"unexpected call {method} {url}")


def _order(oid, route, stage, tool, prompt="SI-01 stands in the bunker.", attach=(), **fields):
    return {"id": oid, "stage": stage, "shot": "s01", "tool": tool, "route": route, "prompt": prompt, "fields": fields,
            "attach": [{"name": n, "file": f} for n, f in attach], "count": 1, "status": "locked", "requests": []}


def _cycle(order, folder):
    """send, then poll once; returns (request, answer). A service that answered within the call hands the outputs
    over at once ("done"), and the same outputs again when asked."""
    req = rest.send(order, folder)
    assert req["status"] in ("sent", "done") and req["id"], req
    got = rest.poll(order, req, folder)
    if req["status"] == "done":
        assert [o.get("data") for o in req["outputs"]] == [o.get("data") for o in got["outputs"]], "kept as handed over"
    return req, got


def run() -> None:
    base = fixtures.workdir("rest")
    saved = {k: os.environ.get(k) for k in rest.KEYS.values()}
    real = rest.request
    try:
        folder = base / "film"
        folder.mkdir()
        (folder / "film.json").write_text(json.dumps({"version": 1, "title": "t", "frame": {"aspect": "16:9",
                                          "width": 1920, "height": 1080, "fps": 24}, "cast": [], "shots": []}))
        for sub in ("sheets", "stills"):
            (folder / sub).mkdir()
        fixtures.still(folder / "sheets", "si01-sheet.png", "navy", "640x360")
        fixtures.still(folder / "stills", "s01.png", "steelblue", "640x360")
        (folder / "song" / "slices").mkdir(parents=True)
        fixtures.ffmpeg("-f", "lavfi", "-i", "sine=f=330:d=6", "-ar", "48000", "-c:a", "pcm_s16le",
                        folder / "song" / "slices" / "s01.wav")
        (folder / "takes").mkdir()
        (folder / "takes" / "s01.mp4").write_bytes(MP4)
        for route, name in rest.KEYS.items():
            os.environ[name] = f"test-{route}-key-xyz"
        fake = Fake()
        rest.request = fake
        sheet = ("sheet", "sheets/si01-sheet.png")
        still = ("still", "stills/s01.png")
        vocal = ("vocal", "song/slices/s01.wav")

        assert rest.TESTED == [] and rest.KEY is None and set(rest.KEYS) == set(rest.BUILDERS)

        # ---- fal: the queue, an endpoint id fixed from fal's list, lip sync with transcription off
        o = _order("st-s01-01", "fal", "still", "gpt-image-2.5", attach=[sheet])
        j = rest.request_for(o, folder)
        assert j["url"] == f"{rest.FAL_QUEUE}/openai/gpt-image-2.5/flare/edit", j["url"]
        assert any("goes to openai/gpt-image-2.5/flare/edit" in n for n in j["notes"]), j["notes"]
        plain = rest.request_for(_order("st-s01-11", "fal", "still", "nano-banana-2.1"), folder)
        assert plain["url"].endswith("/google/nano-banana-2.1") and not plain["notes"], plain["notes"]
        assert j["body"]["image_urls"][0].startswith("data:image/png;base64,") and j["body"]["image_size"] == \
               {"width": 2048, "height": 1152}, rest.shorten(j["body"])
        lip = _order("sg-s01-01", "fal", "sung", "h3-max-lip-sync", attach=[still, vocal], resolution="2K")
        j = rest.request_for(lip, folder)
        assert set(j["body"]) == {"image_url", "audio_url", "resolution", "enable_transcription"}, j["body"].keys()
        assert j["body"]["enable_transcription"] is False and j["body"]["audio_url"].startswith("data:audio/wav")
        req, got = _cycle(lip, folder)
        assert fake.calls[0]["headers"]["Authorization"] == "Key test-fal-key-xyz"
        assert req["check"] == f"{rest.FAL_QUEUE}/minimax/h3-max/requests/fal-1/status", req
        assert fake.calls[1]["url"] == req["check"]
        assert got == {"status": "done", "outputs": [{"url": "https://v3b.fal.media/files/b/x/take.mp4", "ext": ".mp4"}],
                       "error": ""}, got
        fixtures.ffmpeg("-f", "lavfi", "-i", "sine=f=330:d=3", "-ar", "48000", "-c:a", "pcm_s16le",
                        folder / "song" / "slices" / "s02.wav")
        try:
            rest.request_for(_order("sg-s02-01", "fal", "sung", "h3-max-lip-sync",
                                    attach=[still, ("vocal", "song/slices/s02.wav")]), folder)
            raise AssertionError("H3 Max Lip Sync needs at least 5 s of audio")
        except Problem as exc:
            assert "5 to 900 s" in str(exc), exc
        sd = rest.request_for(_order("tk-s01-01", "fal", "take", "seedance-2.5", attach=[still], duration=4.2), folder)
        assert sd["body"]["duration"] == "5" and sd["body"]["generate_audio"] is False, sd["body"]

        # ---- Replicate: official model path, Seedance names, the file fetched with the key
        o = _order("tk-s01-02", "replicate", "take", "seedance-2.5", attach=[still], duration=6)
        j = rest.request_for(o, folder)
        assert j["url"] == f"{rest.REPLICATE}/models/bytedance/seedance-2.5/predictions"
        inp = j["body"]["input"]
        assert inp["image"].startswith("data:image/png") and inp["aspect_ratio"] == "adaptive" and inp["duration"] == 6
        # Seedream 5.0 Pro: the catalog's Replicate path is the one Replicate lists, and its image input name is known
        sj = rest.request_for(_order("st-s01-09", "replicate", "still", "seedream-5-pro", attach=[sheet]), folder)
        assert sj["url"] == f"{rest.REPLICATE}/models/bytedance/seedream-5-pro/predictions", sj["url"]
        assert sj["body"]["input"]["image_input"][0].startswith("data:image/png"), sj["body"]["input"]
        assert not any("is a guess" in n for n in sj.get("notes", [])), sj.get("notes")
        o = _order("st-s01-02", "replicate", "still", "nano-banana-2.1", attach=[sheet])
        assert "image_input" in rest.request_for(o, folder)["body"]["input"]
        fake.calls.clear()
        req, got = _cycle(o, folder)
        assert got["status"] == "done" and got["outputs"][0]["data"] == PNG, got
        assert fake.calls[-1]["url"] == "https://replicate.delivery/x/out"
        assert fake.calls[-1]["headers"]["Authorization"] == "Bearer test-replicate-key-xyz"

        # ---- OpenRouter: images answer at once (kept, then collected); videos by their id
        o = _order("st-s01-03", "openrouter", "still", "seedream-5-pro", attach=[sheet])
        j = rest.request_for(o, folder)
        assert j["url"] == f"{rest.OPENROUTER}/images" and j["body"]["model"] == "bytedance-seed/seedream-5-0-pro"
        assert j["body"]["input_references"][0]["type"] == "image_url" and j["body"]["aspect_ratio"] == "16:9"
        req, got = _cycle(o, folder)
        assert got["status"] == "done" and got["outputs"][0]["data"] == PNG and got["outputs"][0]["ext"] == ".png"
        assert list((folder / "orders" / "landed").glob("st-s01-03--*-1.png")), "the answer is kept on landing"
        o = _order("tk-s01-03", "openrouter", "take", "seedance-2.5", attach=[still], duration=5)
        j = rest.request_for(o, folder)
        assert j["body"]["frame_images"][0]["frame_type"] == "first_frame" and "aspect_ratio" not in j["body"]
        req, got = _cycle(o, folder)
        assert got["status"] == "done" and got["outputs"][0]["data"] == MP4, got
        assert fake.calls[-1]["headers"]["Authorization"] == "Bearer test-openrouter-key-xyz"
        try:
            rest.request_for(_order("sg-s01-02", "openrouter", "sung", "minimax-h3", attach=[still, vocal]), folder)
            raise AssertionError("OpenRouter takes no audio, so no sung shot")
        except Problem as exc:
            assert "minimax" in str(exc) and "public https address" in str(exc), exc
        # a video goes to OpenRouter by a public address (inline only on Gemini Omni): said before anything is sent
        clip = ("motion", "takes/s01.mp4")
        try:
            rest.request_for(_order("tk-s01-12", "openrouter", "take", "seedance-2.5", attach=[clip]), folder)
            raise AssertionError("OpenRouter refuses an inline video on Seedance")
        except Problem as exc:
            assert "\"url\"" in str(exc) and "Nothing was sent" in str(exc), exc
        om = rest.request_for(_order("tk-s01-13", "openrouter", "take", "gemini-omni-1.2", attach=[clip]), folder)
        assert om["body"]["input_references"][0]["video_url"]["url"].startswith("data:video/"), rest.shorten(om["body"])

        # ---- OpenAI: generations with a size in multiples of 16, edits with images as data URLs
        o = _order("st-s01-04", "openai", "still", "gpt-image-2.6")
        j = rest.request_for(o, folder)
        assert j["url"] == f"{rest.OPENAI}/images/generations" and j["body"]["size"] == "2048x1152"
        o = _order("st-s01-05", "openai", "still", "gpt-image-2.6", attach=[sheet, still])
        j = rest.request_for(o, folder)
        assert j["url"] == f"{rest.OPENAI}/images/edits" and len(j["body"]["images"]) == 2
        req, got = _cycle(o, folder)
        assert got["outputs"][0]["data"] == PNG and fake.calls[-1]["headers"]["Authorization"].startswith("Bearer ")
        assert req["status"] == "done" and req["outputs"][0]["data"] == PNG, "an answer within the call comes at once"
        masked = _order("ed-s01-02", "openai", "edit", "gpt-image-2.5", prompt="Close her collar.", attach=[still])
        masked["attach"].append({"name": "the mask: white where the change goes", "file": "sheets/si01-sheet.png",
                                 "role": "mask"})
        j = rest.request_for(masked, folder)
        assert len(j["body"]["images"]) == 1 and j["body"]["mask"]["image_url"].startswith("data:image/png"), j["body"]
        masked.update(route="byteplus", tool="seedream-5-pro")
        j = rest.request_for(masked, folder)
        assert isinstance(j["body"]["image"], str) and any("no mask" in n for n in j["notes"]), (j["notes"], j["body"])
        try:
            rest.request_for(_order("tk-s01-04", "openai", "take", "seedance-2.5", model_id="sora-2"), folder)
            raise AssertionError("OpenAI here makes stills only")
        except Problem:
            pass

        # ---- Gemini: the interactions endpoint, the revision header, inline images; Omni video by file
        o = _order("st-s01-06", "gemini", "still", "nano-banana-2.1", attach=[sheet])
        j = rest.request_for(o, folder)
        assert j["url"] == f"{rest.GEMINI}/interactions" and j["headers"]["Api-Revision"] == rest.GEMINI_REVISION
        assert j["body"]["input"][1]["type"] == "image" and j["body"]["response_format"]["aspect_ratio"] == "16:9"
        req, got = _cycle(o, folder)
        assert got["outputs"][0]["data"] == PNG and "x-goog-api-key" in fake.calls[-1]["headers"]
        o = _order("tk-s01-05", "gemini", "take", "gemini-omni-1.2", attach=[sheet], duration=8)
        j = rest.request_for(o, folder)
        assert j["body"]["response_format"] == {"type": "video", "delivery": "uri", "aspect_ratio": "16:9",
                                                "duration": "8s"}, j["body"]["response_format"]
        req, got = _cycle(o, folder)
        assert got["status"] == "done" and got["outputs"][0]["data"] == MP4, got
        assert rest.poll(o, req, folder)["outputs"][0]["data"] == MP4, "a second look reads what was kept"

        # ---- xAI: images edited with one image; video with a first frame, polled to done
        o = _order("st-s01-07", "xai", "still", "grok-image-2", attach=[sheet])
        j = rest.request_for(o, folder)
        assert j["url"] == f"{rest.XAI}/images/edits" and j["body"]["image"]["type"] == "image_url"
        assert j["body"]["response_format"] == "b64_json"
        # two pictures go as images (xAI's API reference lists it), and the note says how to name them
        two = rest.request_for(_order("st-s01-10", "xai", "still", "grok-image-2", attach=[sheet, still]), folder)
        assert len(two["body"]["images"]) == 2 and "image" not in two["body"], two["body"].keys()
        assert any("<IMAGE_0>" in n for n in two.get("notes", [])), two.get("notes")
        assert not any("not shown in xAI's docs" in n for n in two.get("notes", [])), two.get("notes")
        req, got = _cycle(o, folder)
        assert got["outputs"][0]["ext"] == ".jpg"
        o = _order("tk-s01-06", "xai", "take", "grok-imagine-video-1.5", attach=[still], duration=20)
        j = rest.request_for(o, folder)
        assert j["body"]["duration"] == 15 and "image" in j["body"] and "aspect_ratio" not in j["body"]
        req, got = _cycle(o, folder)
        assert got["outputs"] == [{"url": "https://vidgen.x.ai/a/video.mp4"}], got

        # ---- BytePlus: Seedream with the 2K size and no watermark; Seedance tasks with roles
        o = _order("st-s01-08", "byteplus", "still", "seedream-5-pro", attach=[sheet])
        j = rest.request_for(o, folder)
        assert j["body"]["size"] == "2816x1584" and j["body"]["watermark"] is False
        assert j["body"]["image"].startswith("data:image/png;base64,")
        req, got = _cycle(o, folder)
        assert got["outputs"][0]["data"] == PNG
        o = _order("sg-s01-03", "byteplus", "sung", "seedance-2.5", attach=[still, vocal], duration=6)
        j = rest.request_for(o, folder)
        roles = [(c["type"], c.get("role")) for c in j["body"]["content"]]
        assert roles == [("text", None), ("image_url", "reference_image"), ("audio_url", "reference_audio")], roles
        assert j["body"]["content"][2]["audio_url"]["url"].startswith("data:audio/wav;base64,")
        assert j["body"]["generate_audio"] is True and j["body"]["ratio"] == "16:9" and j["body"]["duration"] == 6
        req, got = _cycle(o, folder)
        assert got["outputs"] == [{"url": "https://ark.example/v.mp4", "ext": ".mp4"}]
        mixed = rest.request_for(_order("tk-s01-08", "byteplus", "take", "seedance-2.5", attach=[still, sheet]), folder)
        assert [c.get("role") for c in mixed["body"]["content"]] == [None, "first_frame"], mixed["body"]["content"]
        assert any("left out" in n for n in mixed["notes"]) and mixed["body"]["ratio"] == "adaptive"
        try:
            rest.request_for(_order("ed-s01-01", "byteplus", "edit", "seedance-2.5", attach=[("take", "takes/s01.mp4")]), folder)
            raise AssertionError("BytePlus takes a video only by public address")
        except Problem as exc:
            assert "url" in str(exc)

        # ---- MiniMax: H3 at 2K, a sung shot by reference image and audio, never audio alone
        o = _order("sg-s01-04", "minimax", "sung", "minimax-h3", attach=[still, vocal], duration=6)
        j = rest.request_for(o, folder)
        assert j["url"] == f"{rest.MINIMAX}/v2/video_generation" and j["body"]["resolution"] == "2K"
        assert [c.get("role") for c in j["body"]["content"]] == [None, "reference_image", "reference_audio"]
        assert j["body"]["ratio"] == "adaptive" and j["body"]["generate_audio"] is True and j["body"]["duration"] == 6
        req, got = _cycle(o, folder)
        assert got["outputs"] == [{"url": "https://cdn.example/h3.mp4", "ext": ".mp4"}]
        t2v = rest.request_for(_order("tk-s01-07", "minimax", "take", "minimax-h3", model_id="MiniMax-H3-Max"), folder)
        assert t2v["body"]["ratio"] == "16:9" and t2v["body"]["resolution"] == "768P" and t2v["body"]["duration"] == 5
        try:
            rest.request_for(_order("sg-s01-05", "minimax", "sung", "minimax-h3", attach=[vocal]), folder)
            raise AssertionError("H3 never takes audio as its only reference")
        except Problem:
            pass

        # ---- fields.input reaches the body as the provider names it; a missing file is a plain Problem
        j = rest.request_for(_order("st-s01-09", "fal", "still", "seedream-5-pro", attach=[sheet],
                            input={"num_images": 2, "output_format": "png"}), folder)
        assert j["body"]["num_images"] == 2 and j["body"]["output_format"] == "png"
        try:
            rest.request_for(_order("st-s01-10", "fal", "still", "seedream-5-pro", attach=[("x", "stills/missing.png")]), folder)
            raise AssertionError("a missing attachment must be refused")
        except Problem as exc:
            assert "missing.png" in str(exc)

        # ---- a paid request goes once (none of these providers takes an idempotency key); reads may be retried
        assert fake.calls and all(c["once"] is (c["method"] == "POST") for c in fake.calls), \
            [(c["method"], c["url"], c["once"]) for c in fake.calls if c["once"] is not (c["method"] == "POST")]
        # taken, and its answer cannot be read or followed: it may be made, so it is Unanswered (make marks the take
        # unknown and never sends it again), not a Problem (make would send it again on the next run)
        n_sent = len(fake.calls)
        for answer, words in (((200, {}, b"<html>busy</html>"), "not JSON"),
                              ((200, {"Content-Type": "application/json"}, b'{"status": "queued"}'), "no id to follow")):
            rest.request = lambda *a, answer=answer, **k: answer
            try:
                rest.send(_order("tk-s01-09", "fal", "take", "seedance-2.5", attach=[still], duration=5), folder)
                raise AssertionError("an answer that cannot be followed must not be a plain Problem")
            except Problem as exc:
                raise AssertionError(f"a Problem makes make send it again: {exc}")
            except rest.Unanswered as exc:
                assert words in str(exc), exc
        rest.request = fake
        assert len(fake.calls) == n_sent
        # asking about a take: only the provider's own word fails it; trouble on the way back leaves it out there
        lip = _order("sg-s01-01", "fal", "sung", "h3-max-lip-sync", attach=[still, vocal], resolution="2K")
        blip = Problem("GET https://queue.fal.run/x kept failing after 5 tries: timed out")
        gone = Problem("GET https://queue.fal.run/x was refused (404): {\"detail\": \"Request not found\"}")
        gone.status = 404
        key_trouble = Problem("GET https://queue.fal.run/x was refused (401): {\"detail\": \"Unauthorized\"}")
        key_trouble.status = 401
        for error, fails in ((blip, False), (gone, True), (key_trouble, False)):
            def raising(*a, error=error, **k):
                raise error
            rest.request = raising
            try:
                got = rest.poll(lip, {"id": "fal-1", "status": "sent"}, folder)
                assert fails and got["status"] == "failed" and "404" in got["error"], got
            except Problem as exc:
                assert not fails and exc is error, exc
        rest.request = fake

        # ---- previews: keys masked, data shortened, nothing sent; the key never lands in the film
        n = len(fake.calls)
        for route, tool, stage in (("fal", "seedream-5-pro", "still"), ("replicate", "seedance-2.5", "take"),
                                   ("openrouter", "seedream-5-pro", "still"), ("openai", "gpt-image-2.6", "still"),
                                   ("gemini", "nano-banana-2.1", "still"), ("xai", "grok-image-2", "still"),
                                   ("byteplus", "seedream-5-pro", "still"), ("minimax", "minimax-h3", "take")):
            pv = rest.preview(_order(f"pv-{route}", route, stage, tool, attach=[sheet]), folder)
            text = json.dumps(pv)
            assert "test-" not in text and "****" in text and "base64," not in text, (route, text[:300])
            assert pv["tested"] is False and pv["key"] == rest.KEYS[route]
        assert len(fake.calls) == n, "previews never call the network"
        for p in folder.rglob("*"):
            if p.is_file():
                assert b"-key-xyz" not in p.read_bytes(), p
    finally:
        rest.request = real
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        fixtures.cleanup(base)
