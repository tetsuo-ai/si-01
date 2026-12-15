"""Comfy Router connector, offline: request bodies per model, the masked preview, size refusals before any call,
queue submit and polling, the synchronous sound path, and reading each model's result. A fake replaces HTTP, so
nothing leaves this computer and no key is needed (a made-up one is set for the run)."""

from __future__ import annotations

import base64
import json
import os
import re
from pathlib import Path

import fixtures
from si01kit import keys
from si01kit.adapters import comfy_router as cr
from si01kit.out import Problem

SECRET = "comfyui-test-made-up-key-0000"
RID = "6f1a1a6e-6a53-4a5f-9d3a-2b3b0a1f9c21"
UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


class FakeHTTP:
    """Stands in for adapters.request: answers from a list of (method, url part, answer) and records each call."""

    def __init__(self, routes=()):
        self.routes = list(routes)
        self.calls = []

    def __call__(self, method, url, headers=None, body=None, timeout=120.0, tries=5, secret=None):
        self.calls.append({"method": method, "url": url, "headers": dict(headers or {}), "body": body})
        for m, part, answer in self.routes:
            if m == method and part in url:
                if isinstance(answer, Exception):
                    raise answer
                return answer(url, body) if callable(answer) else answer
        raise AssertionError(f"unexpected call: {method} {url}")


def _json(doc, status=200, hdrs=None):
    return status, {"Content-Type": "application/json", **(hdrs or {})}, json.dumps(doc).encode()


def _refused(method, url, code, doc):
    # the same words adapters.request uses for a refusal
    return Problem(f"{method} {url} was refused ({code}): {json.dumps(doc)[:400]}")


def _folder() -> Path:
    base = fixtures.workdir("router")
    for sub in ("sheets", "stills", "takes", "song/slices", "orders"):
        (base / sub).mkdir(parents=True, exist_ok=True)
    fixtures.still(base / "sheets", "si01-sheet.jpg", "navy", "300x360")
    fixtures.still(base / "stills", "s01.png", "darkred", "320x180")
    fixtures.take(base / "takes", "s02.mp4", seconds=2.0, size="320x180")
    fixtures.ffmpeg("-f", "lavfi", "-i", "sine=frequency=330:sample_rate=48000:duration=6", "-ac", "2",
                    base / "song" / "slices" / "s03.wav")
    film = {"version": 1, "title": "Router test", "slug": "router-test", "created": "2026-11-27T10:00:00+00:00",
            "frame": {"aspect": "16:9", "width": 1920, "height": 1080, "fps": 24},
            "shots": [{"id": "s01", "start": 0.0, "end": 2.5, "kind": "still"},
                      {"id": "s02", "start": 2.5, "end": 7.1, "kind": "shot"},
                      {"id": "s03", "start": 7.1, "end": 12.7, "kind": "sung"}]}
    (base / "film.json").write_text(json.dumps(film), encoding="utf-8")
    return base


def _order(oid, stage, tool, attach=(), **fields):
    return {"id": oid, "stage": stage, "shot": fields.pop("shot", ""), "tool": tool, "route": "router",
            "prompt": fields.pop("prompt", "Image 1: SI-01's reference sheet. She stands at the rail at dawn."),
            "fields": fields, "attach": [dict(a) for a in attach], "count": 1, "status": "locked", "requests": []}


SHEET = {"name": "sheet", "file": "sheets/si01-sheet.jpg"}
STILL = {"name": "still", "file": "stills/s01.png"}
VOCAL = {"name": "vocal", "file": "song/slices/s03.wav"}
TAKE = {"name": "take", "file": "takes/s02.mp4"}


def _raises(fn, *words):
    try:
        fn()
    except Problem as exc:
        text = str(exc)
        for w in words:
            assert w in text, f"{w!r} not in: {text}"
        return text
    raise AssertionError(f"no Problem raised; wanted one naming {words}")


def _bodies(folder):
    # Seedream still: her sheet inline, the size for 16:9, no watermark, the queue route
    p = cr.preview(_order("st-s01-01", "still", "seedream-5-pro", [SHEET]), folder)
    assert p["model"] == "byteplus/seedream-5-0-pro-260628" and p["delivery"] == "queued"
    assert p["url"] == cr.BASE + "byteplus/seedream-5-0-pro-260628/requests"
    b = p["body"]
    assert b["size"] == "2048x1152" and b["watermark"] is False and b["response_format"] == "url"
    assert b["image"][0].startswith("<sheets/si01-sheet.jpg:"), b["image"]
    assert p["headers"]["X-API-Key"] == "****" and UUID.match(p["headers"]["Idempotency-Key"])
    assert SECRET not in json.dumps(p), "the preview shows the key"
    assert p["body_bytes"] > 1000 and p["files"][0]["bytes"] > 0

    # GPT Image 2.6 from tools.json, a 9:16 still, high quality, the sheet as an edit input
    b = cr.preview(_order("st-s01-02", "still", "gpt-image-2.6", [SHEET], aspect="9:16"), folder)["body"]
    assert b["size"] == "1152x2048" and b["quality"] == "high" and len(b["image"]) == 1
    p = cr.preview(_order("st-s01-03", "still", "gpt-image-2.5", [SHEET]), folder)
    assert p["model"] == "openai/gpt-image-2.5-sunburst"

    # Nano Banana: Google's parts, bare base64, the ratio and 2K
    b = cr.preview(_order("st-s01-04", "still", "nano-banana-2.1", [SHEET]), folder)["body"]
    parts = b["contents"][0]["parts"]
    assert parts[0]["inlineData"]["mimeType"] == "image/jpeg" and parts[-1]["text"].startswith("Image 1")
    assert b["generationConfig"]["imageConfig"] == {"aspectRatio": "16:9", "imageSize": "2K"}

    # FLUX 3 takes bare base64 (no data: prefix)
    plan = cr._Plan(_order("st-s01-05", "still", "flux-3", [SHEET]), folder)
    body = plan.body()
    assert not body["images"][0].startswith("data:") and base64.b64decode(body["images"][0])[:2] == b"\xff\xd8"

    # Recraft takes words only: attachments are refused, never dropped
    _raises(lambda: cr.preview(_order("st-s01-06", "still", "recraft-4.1", [SHEET]), folder), "words only")

    # Seedance first-frame take: the still is frame 0, the sheet stays out with a note, no ratio, 480p, no own sound
    p = cr.preview(_order("tk-s02-01", "take", "seedance-2.5", [SHEET, STILL], shot="s02", duration=5,
                          resolution="480p"), folder)
    c = p["body"]["content"]
    assert [x["type"] for x in c] == ["text", "image_url"] and c[1]["role"] == "first_frame"
    assert c[1]["image_url"]["url"].startswith("<stills/s01.png:")
    assert "ratio" not in p["body"] and p["body"]["resolution"] == "480p" and p["body"]["duration"] == 5
    assert p["body"]["generate_audio"] is False and any("sheets/si01-sheet.jpg" in n for n in p["notes"])
    # without a duration it comes from the shot (4.6 s, rounded up to 5)
    assert cr.preview(_order("tk-s02-02", "take", "seedance-2.5", [STILL], shot="s02"), folder)["body"]["duration"] == 5

    # a Seedance edit of a local video cannot go inline
    _raises(lambda: cr.preview(_order("ed-s02-01", "edit", "seedance-2.5", [TAKE], mode="edit"), folder),
            "public https link")
    # ...but a link can
    b = cr.preview(_order("ed-s02-02", "edit", "seedance-2.5",
                          [{"name": "take", "url": "https://example.com/take.mp4"}], mode="edit"), folder)["body"]
    assert b["duration"] == -1 and b["omni_reference_task_type"] == "edit" and "ratio" not in b

    # MiniMax H3 sung take: reference mode, the still as Image 1, the vocal as Audio 1, its length sets the take
    plan = cr._Plan(_order("sg-s03-01", "sung", "minimax-h3", [STILL, VOCAL], shot="s03"), folder)
    body = plan.body()
    roles = [(x["type"], x.get("role")) for x in body["content"]]
    assert roles == [("text", None), ("image_url", "reference_image"), ("audio_url", "reference_audio")], roles
    assert body["content"][2]["audio_url"]["url"].startswith("data:audio/wav;base64,")
    assert body["duration"] == 6 and body["resolution"] == "768P" and body["ratio"] == "16:9"
    # audio is never the only reference
    _raises(lambda: cr.preview(_order("sg-s03-02", "sung", "minimax-h3", [VOCAL], shot="s03"), folder),
            "only reference")

    # Gemini Omni takes no sound; Veo snaps the length to 4, 6 or 8; Kling sends bare base64 frames
    _raises(lambda: cr.preview(_order("tk-s02-03", "take", "gemini-omni-1.2", [STILL, VOCAL]), folder), "no sound")
    b = cr.preview(_order("tk-s02-04", "take", "gemini-omni-1.2", [STILL], duration=5), folder)["body"]
    assert b["input"][0]["type"] == "image" and b["response_format"]["duration"] == "5s"
    p = cr.preview(_order("tk-s02-05", "take", "veo-3.1", [STILL], duration=5), folder)
    assert p["body"]["parameters"]["durationSeconds"] == 6 and any("seconds" in n for n in p["notes"])
    # with reference pictures Veo 3.1 makes 8 s only (Vertex's model page): a 5 s shot asks for 8, with a note
    p = cr.preview(_order("tk-s02-12", "take", "veo-3.1", [SHEET], duration=5, mode="reference"), folder)
    assert "referenceImages" in p["body"]["instances"][0] and p["body"]["parameters"]["durationSeconds"] == 8, p["body"]
    assert any("takes 8 seconds" in n for n in p["notes"]), p["notes"]
    plan = cr._Plan(_order("tk-s02-06", "take", "kling-4", [STILL], duration=5), folder)
    body = plan.body()
    assert body["contents"][1]["type"] == "first_frame" and not body["contents"][1]["url"].startswith("data:")
    # Wan takes sound only as a link
    _raises(lambda: cr.preview(_order("sg-s03-03", "sung", "wan-3", [STILL, VOCAL], mode="reference"), folder),
            "public https link")

    # ElevenLabs runs synchronously; a voice line needs a voice id
    p = cr.preview(_order("fx-01", "sfx", "elevenlabs-sfx", prompt="Wind on a rooftop at dawn.", duration=4),
                   folder)
    assert p["delivery"] == "synchronous" and p["url"] == cr.BASE + "elevenlabs/eleven_sfx_v3"
    assert p["body"] == {"text": "Wind on a rooftop at dawn.", "duration_seconds": 4.0}
    _raises(lambda: cr.preview(_order("vo-l01-01", "voice", "elevenlabs-v4", prompt="Hello."), folder), "voice id")

    # fields.body reaches the request last; a model path in the order wins over tools.json
    b = cr.preview(_order("st-s01-07", "still", "seedream-5-pro", [SHEET], model="byteplus/seedream-5-5-261028",
                          body={"optimize_prompt_options": {"mode": "standard"}}), folder)
    assert b["model"] == "byteplus/seedream-5-5-261028" and b["body"]["optimize_prompt_options"]["mode"] == "standard"


def _limits(folder):
    fake = FakeHTTP()
    cr.request = fake
    # a body over the cap is refused before any call
    saved = cr.BODY_CAP
    cr.BODY_CAP = 600  # the made-up sheet is small; the prompt and the sheet together pass this
    try:
        _raises(lambda: cr.send(_order("st-s01-08", "still", "seedream-5-pro", [SHEET]), folder), "100 MiB",
                "si01-sheet.jpg")
    finally:
        cr.BODY_CAP = saved
    # a picture over GPT Image's own 25 MiB is refused too
    big = folder / "stills" / "big.png"
    with big.open("wb") as fh:
        fh.truncate(26 * 1024 * 1024)
    _raises(lambda: cr.send(_order("st-s01-09", "still", "gpt-image-2.6", [{"file": "stills/big.png"}]), folder),
            "25.0 MiB")
    big.unlink()
    assert not fake.calls, "something was sent for an oversized order"
    # the key goes to api.comfy.org only
    _raises(lambda: cr._call("GET", "https://example.com/steal", {"X-API-Key": SECRET}), "api.comfy.org")


def _queue(folder):
    order = _order("tk-s02-07", "take", "seedance-2.5", [STILL], shot="s02", duration=5, resolution="480p")
    submitted = _json({"request_id": RID, "status": "IN_QUEUE", "queue_position": 2,
                       "status_url": f"{cr.BASE}x/requests/{RID}/status", "estimate": {"source": "unknown"}}, 201)
    fake = FakeHTTP([("POST", "/requests", submitted)])
    cr.request = fake
    key = cr.preview(order, folder)["headers"]["Idempotency-Key"]
    sent = cr.send(order, folder)
    assert sent["id"] == RID and sent["status"] == "sent" and sent["take"] == 1 and sent["idempotency_key"] == key
    assert "estimate" not in json.dumps(sent) and SECRET not in json.dumps(sent)
    call = fake.calls[0]
    assert call["url"] == cr.BASE + "byteplus/dreamina-seedance-2-5-260628/requests"
    assert call["headers"]["X-API-Key"] == SECRET and call["headers"]["Idempotency-Key"] == key
    assert call["body"]["content"][1]["image_url"]["url"].startswith("data:image/png;base64,")
    # the same take again makes the same key (a rerun collects the first run); the next take makes a new one
    assert cr.send(order, folder)["idempotency_key"] == key
    order["requests"].append({"id": RID, "status": "failed"})
    assert cr.send(order, folder)["idempotency_key"] != key
    order["requests"].append({"id": RID, "status": "sent"})
    _raises(lambda: cr.send(order, folder), "already has its 1 take")

    # polling: queued, running with a wait, done with a link; the model path comes from the request
    req = {"id": RID, "model": "byteplus/dreamina-seedance-2-5-260628"}
    cr.request = FakeHTTP([("GET", "/status", _json({"request_id": RID, "status": "IN_QUEUE", "queue_position": 1}))])
    assert cr.poll(order, req, folder)["status"] == "sent"
    cr.request = FakeHTTP([("GET", "/status", _json({"status": "IN_PROGRESS"}, hdrs={"Retry-After": "7"}))])
    got = cr.poll(order, req, folder)
    assert got["status"] == "running" and got["wait"] == 7
    result = {"content": {"video_url": "https://storage.example/v.mp4?sig=1"}, "id": "cgt-1", "status": "succeeded",
              "resolution": "480p", "duration": 5}
    fake = FakeHTTP([("GET", "/status", _json({"status": "COMPLETED"})), ("GET", f"/requests/{RID}", _json(result))])
    cr.request = fake
    got = cr.poll(order, req, folder)
    assert got["status"] == "done" and got["outputs"] == [{"url": "https://storage.example/v.mp4?sig=1", "ext": ".mp4"}]
    assert got["facts"]["id"] == "cgt-1"
    assert fake.calls[1]["url"] == f"{cr.BASE}byteplus/dreamina-seedance-2-5-260628/requests/{RID}"
    # a refusal: COMPLETED with an error_type, the reason from the first collect
    url = f"{cr.BASE}byteplus/dreamina-seedance-2-5-260628/requests/{RID}"
    cr.request = FakeHTTP([("GET", "/status", _json({"status": "COMPLETED", "error_type": "content_policy_violation"})),
                           ("GET", f"/requests/{RID}", _refused("GET", url, 422, {
                               "detail": "refused", "error_type": "content_policy_violation",
                               "upstream_detail": "The output video was flagged."}))])
    got = cr.poll(order, req, folder)
    assert got["status"] == "failed" and "content rules" in got["error"] and "flagged" in got["error"]
    # past 24 hours
    cr.request = FakeHTTP([("GET", "/status", _refused("GET", url + "/status", 410, {"detail": "gone",
                                                                                    "error_type": "result_expired"}))])
    assert "24 hours" in cr.poll(order, req, folder)["error"]
    # done, and the answer lost on the way back: the take stays out (make asks again; a "failed" here made the next
    # make send a new take, a new key and a second charge, while Router still held the first for 24 hours)
    cr.request = FakeHTTP([("GET", "/status", _json({"status": "COMPLETED"})),
                           ("GET", f"/requests/{RID}", Problem(f"GET {url} kept failing after 3 tries: timed out"))])
    _raises(lambda: cr.poll(order, req, folder), "kept failing")
    # done, and gone by the time it is read: that ends the take
    cr.request = FakeHTTP([("GET", "/status", _json({"status": "COMPLETED"})),
                           ("GET", f"/requests/{RID}", _refused("GET", url, 410, {"detail": "gone",
                                                                                 "error_type": "result_expired"}))])
    got = cr.poll(order, req, folder)
    assert got["status"] == "failed" and "24 hours" in got["error"] and got["error_type"] == "result_expired", got
    # no credits on submit: nothing queued, a plain message
    cr.request = FakeHTTP([("POST", "/requests", _refused("POST", url, 402, {"detail": "x",
                                                                            "error_type": "insufficient_credits"}))])
    _raises(lambda: cr.send(_order("tk-s02-08", "take", "seedance-2.5", [STILL], duration=5), folder),
            "no credits", "nothing was queued")


def _sync(folder):
    order = _order("fx-02", "sfx", "elevenlabs-sfx", prompt="Wind on a rooftop at dawn.", duration=3)
    sound = b"ID3" + bytes(400)
    fake = FakeHTTP([("POST", "elevenlabs/eleven_sfx_v3", (200, {"Content-Type": "audio/mpeg"}, sound))])
    cr.request = fake
    sent = cr.send(order, folder)
    assert fake.calls[0]["url"] == cr.BASE + "elevenlabs/eleven_sfx_v3", "a synchronous model went to the queue"
    held = folder / "orders" / "router" / "fx-02-1.mp3"
    assert sent["status"] == "sent" and held.read_bytes() == sound and UUID.match(sent["id"])
    cr.request = FakeHTTP()  # no call: the held sound is handed over
    got = cr.poll(order, {"id": sent["id"], "take": 1}, folder)
    assert got["status"] == "done" and got["outputs"] == [{"data": sound, "ext": ".mp3"}]


def _results():
    png = base64.b64encode(b"\x89PNG\r\n\x1a\n" + bytes(20)).decode()
    mp4 = base64.b64encode(b"\x00\x00\x00\x18ftypmp42" + bytes(20)).decode()
    cases = {
        "gpt-image": ({"data": [{"b64_json": png}], "output_format": "png"}, "data", ".png"),
        "seedream": ({"data": [{"url": "https://ark.example/a.png", "size": "2048x1152"}]}, "url", ""),
        "nano-banana": ({"candidates": [{"content": {"parts": [{"inlineData": {"data": png,
                                                                              "mimeType": "image/png"}}]}}]}, "data",
                        ".png"),
        "grok-image": ({"data": [{"url": "https://x.example/i.jpg"}]}, "url", ""),
        "flux": ({"id": "t", "status": "Ready", "result": {"sample": "https://bfl.example/s.png"}}, "url", ""),
        "ideogram": ({"data": [{"url": "https://ideo.example/i.png", "is_image_safe": True}]}, "url", ""),
        "recraft": ({"created": 1, "credits": 1, "data": [{"url": "https://rc.example/i.png"}]}, "url", ""),
        "h3": ({"task": {"content": {"url": "https://mm.example/v.mp4"}, "status": "succeeded"}}, "url", ".mp4"),
        "omni": ({"status": "completed", "steps": [{"type": "model_output", "content": [
            {"type": "video", "mime_type": "video/mp4", "data": mp4}]}]}, "data", ".mp4"),
        "kling": ({"code": 0, "data": [{"status": "succeeded", "outputs": [{"type": "video",
                                                                           "url": "https://k.example/v.mp4"}]}]},
                  "url", ".mp4"),
        "kling-avatar": ({"data": {"task_status": "succeed",
                                   "task_result": {"videos": [{"url": "https://k.example/a.mp4"}]}}}, "url", ".mp4"),
        "aleph": ({"id": "r", "status": "SUCCEEDED", "output": ["https://rw.example/v.mp4"]}, "url", ".mp4"),
        "veo": ({"done": True, "response": {"videos": [{"bytesBase64Encoded": mp4, "mimeType": "video/mp4"}]}}, "data",
                ".mp4"),
        "grok-video": ({"video": {"url": "https://x.example/v.mp4"}}, "url", ".mp4"),
        "luma": ({"state": "completed", "output": [{"type": "video", "url": "https://l.example/v.mp4"}]}, "url",
                 ".mp4"),
        "wan": ({"output": {"task_id": "w", "task_status": "SUCCEEDED", "video_url": "https://w.example/v.mp4"}}, "url",
                ".mp4"),
    }
    for family, (doc, what, ext) in cases.items():
        outs, err, _ = cr.collect(family, doc)
        assert not err and len(outs) == 1 and what in outs[0], (family, outs, err)
        if ext:
            assert outs[0].get("ext") == ext, (family, outs[0].get("ext"))
    # failures read as failures
    assert cr.collect("h3", {"task": {"status": "failed", "error": {"message": "bad input"}}})[1] == "bad input"
    assert "Moderated" in cr.collect("flux", {"status": "Content Moderated", "result": {}})[1]
    assert cr.collect("seedance", {"status": "failed", "error": {"message": "OutputVideoSensitiveContentDetected"}})[1]
    assert cr.collect("wan", {"output": {"task_status": "FAILED"}, "message": "no"})[1] == "no"


def _drafts(folder):
    """A Seedance draft's task id comes back as info and as its file's meta (si01.py order take --final-from reads
    it); the final made from it asks for content draft_task at 1080p; an H3 final is the take made again at 2K."""
    req = {"id": RID, "model": "byteplus/dreamina-seedance-2-5-260628"}
    result = {"content": {"video_url": "https://storage.example/d.mp4?sig=2"}, "id": "cgt-draft-7",
              "status": "succeeded", "resolution": "480p", "duration": 5}
    for fields, drafted in (({"duration": 5, "quality": "draft"}, True), ({"duration": 5, "draft": True}, True),
                            ({"duration": 5, "quality": "final"}, False)):
        cr.request = FakeHTTP([("GET", "/status", _json({"status": "COMPLETED"})),
                               ("GET", f"/requests/{RID}", _json(result))])
        got = cr.poll(_order("tk-s02-09", "take", "seedance-2.5", [STILL], **fields), req, folder)
        assert got["status"] == "done" and got["facts"]["id"] == "cgt-draft-7", got
        if drafted:
            assert got["info"] == {"draft_task_id": "cgt-draft-7"}, got
            assert got["outputs"][0]["meta"] == {"draft_task_id": "cgt-draft-7"}, got["outputs"]
        else:
            assert "info" not in got and "meta" not in got["outputs"][0], got
    body = cr.preview(_order("tk-s02-10", "take", "seedance-2.5", [], draft_task="cgt-draft-7", quality="final"),
                      folder)["body"]
    assert body["content"] == [{"type": "draft_task", "draft_task": {"id": "cgt-draft-7"}}], body
    assert body["resolution"] == "1080p" and "draft" not in body, body
    take = dict(TAKE, role="video")
    b = cr.preview(_order("tk-s02-11", "take", "minimax-h3", [take], mode="regenerate", quality="final", duration=5),
                   folder)["body"]
    roles = [c.get("role") for c in b["content"]]
    assert roles == [None, "base_video"] and b["resolution"] == "2K", (roles, b.get("resolution"))
    assert b["content"][1]["video_url"]["url"].startswith("<takes/s02.mp4:"), b["content"][1]  # inline, shortened


def run() -> None:
    folder = _folder()
    real_request, real_store = cr.request, keys._store_get
    had = os.environ.get(cr.KEY)
    os.environ[cr.KEY] = SECRET
    try:
        assert cr.KEY == "COMFY_API_KEY" and cr.BODY_CAP == 104_857_600
        _bodies(folder)
        _limits(folder)
        _queue(folder)
        _sync(folder)
        _results()
        _drafts(folder)
        # with no key anywhere the preview still works and says how to add one; send says so too
        del os.environ[cr.KEY]
        keys._store_get = lambda name: None
        p = cr.preview(_order("st-s01-10", "still", "seedream-5-pro", [SHEET]), folder)
        assert p["headers"]["X-API-Key"].startswith("(no key yet")
        cr.request = FakeHTTP()
        _raises(lambda: cr.send(_order("st-s01-11", "still", "seedream-5-pro", [SHEET]), folder), "COMFY_API_KEY")
    finally:
        cr.request, keys._store_get = real_request, real_store
        if had is None:
            os.environ.pop(cr.KEY, None)
        else:
            os.environ[cr.KEY] = had
        fixtures.cleanup(folder)


if __name__ == "__main__":
    run()
    print("router: pass")
