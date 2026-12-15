"""adapters: the HTTP helper every connector shares, offline (urlopen and the clock are stand-ins; nothing is sent).

A certificate failure is said at once, with what to do (on a Mac: Python from python.org runs Install
Certificates.command once), and never waited on; a network blip is tried again, with no wait after the last try; a
busy service's Retry-After is kept; and a downloaded result never takes a file ending with a colon in it, which on
Windows writes a hidden stream instead of the file. A paid request sent once (no idempotency key) is never sent a
second time after it may have reached the provider: a timeout or a lost answer after it went out, or a gateway's
502 or 504, stop at once as Unanswered, which make marks unknown; a short answer is a Problem, never a traceback.
"""

from __future__ import annotations

import http.client
import ssl
import urllib.error
from pathlib import Path

import fixtures


def run():
    from si01kit import adapters
    from si01kit.out import Problem

    real_open, real_sleep, real_system = adapters.urllib.request.urlopen, adapters.time.sleep, adapters.platform.system
    real_download = adapters.download
    slept: list = []
    calls: list = []

    def failing(error):
        def opener(req, timeout=None, **kw):
            calls.append(req.full_url)
            raise error
        return opener

    work = fixtures.workdir("adapters")
    try:
        adapters.time.sleep = slept.append
        # a certificate that cannot be checked: no retries, no waiting, the fix in a sentence
        bad = urllib.error.URLError(ssl.SSLCertVerificationError(
            1, "[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: unable to get local issuer certificate"))
        for system, needle in (("Darwin", "Install Certificates.command"), ("Linux", "company proxy")):
            adapters.platform.system = lambda s=system: s
            adapters.urllib.request.urlopen = failing(bad)
            calls.clear()
            try:
                adapters.request("POST", "https://api.example.invalid/v2/models/x", body={"a": 1}, secret="sk-made-up")
                raise AssertionError("a certificate failure must stop at once")
            except Problem as exc:
                said = str(exc)
            assert len(calls) == 1 and not slept, (calls, slept)
            assert "api.example.invalid failed its certificate check, so nothing was sent" in said and needle in said, said
            assert "sk-made-up" not in said
        import sys
        adapters.platform.system = lambda: "Darwin"
        folder = f"Python {sys.version_info.major}.{sys.version_info.minor}"
        assert f"/Applications/{folder}/Install Certificates.command" in adapters.certificate_hint()
        adapters.platform.system = lambda: "Linux"
        assert adapters.certificates_missing() is False, "only a Mac's Python can come with no certificates"
        adapters.platform.system = real_system

        # a blip: tried again with growing waits, and no wait after the last try
        adapters.urllib.request.urlopen = failing(urllib.error.URLError(ConnectionRefusedError(111, "refused")))
        calls.clear()
        try:
            adapters.request("GET", "http://127.0.0.1:9/x", tries=3)
            raise AssertionError("three failed tries must be a Problem")
        except Problem as exc:
            assert "kept failing after 3 tries" in str(exc), exc
        assert len(calls) == 3 and slept == [2.0, 4.0], (calls, slept)

        # a busy service: its Retry-After is kept, and the last try is not waited after either
        slept.clear()
        busy = urllib.error.HTTPError("http://127.0.0.1:9/x", 429, "busy", {"Retry-After": "7"}, None)
        adapters.urllib.request.urlopen = failing(busy)
        try:
            adapters.request("GET", "http://127.0.0.1:9/x", tries=2)
            raise AssertionError("a service busy every time must be a Problem")
        except Problem:
            pass
        assert len(slept) == 1 and 7.0 <= slept[0] < 8.0, slept

        # a paid request sent once: what went out and lost its answer is never sent again, and is not a Problem (a
        # Problem tells make nothing reached the provider, so the next make would send it again)
        url = "https://api.example.invalid/v1/images/generations"
        sent_out = [TimeoutError("timed out"), ConnectionResetError(104, "reset"),
                    http.client.RemoteDisconnected("Remote end closed connection without response"),
                    http.client.IncompleteRead(b"{", 40),
                    urllib.error.HTTPError(url, 504, "gateway timeout", {}, None),
                    urllib.error.HTTPError(url, 502, "bad gateway", {}, None),
                    urllib.error.HTTPError(url, 524, "a timeout occurred", {}, None)]
        for error in sent_out:
            adapters.urllib.request.urlopen = failing(error)
            calls.clear()
            try:
                adapters.request("POST", url, body={"prompt": "x"}, secret="sk-made-up", once=True)
                raise AssertionError(f"{error!r} must stop a paid request at once")
            except adapters.Unanswered as exc:
                assert not isinstance(exc, Problem) and "may have made it" in str(exc) and "sk-made-up" not in str(exc)
            assert len(calls) == 1, (error, calls)
        # what never reached the provider is still tried again, sent once or not: a connection never made, a 429, a 503
        for error in (urllib.error.URLError(ConnectionRefusedError(111, "refused")),
                      urllib.error.HTTPError(url, 429, "busy", {}, None),
                      urllib.error.HTTPError(url, 503, "overloaded", {}, None)):
            adapters.urllib.request.urlopen = failing(error)
            calls.clear()
            try:
                adapters.request("POST", url, body={"prompt": "x"}, tries=3, once=True)
                raise AssertionError("three failed tries must be a Problem")
            except Problem as exc:
                assert "kept failing after 3 tries" in str(exc), exc
            assert len(calls) == 3, (error, calls)
        # a short answer to a plain read is tried again, then a Problem (it was a raw traceback before)
        adapters.urllib.request.urlopen = failing(http.client.IncompleteRead(b"{", 40))
        calls.clear()
        try:
            adapters.request("GET", url, tries=2)
            raise AssertionError("a short answer every time must be a Problem")
        except Problem as exc:
            assert "kept failing after 2 tries" in str(exc) and "IncompleteRead" in str(exc), exc
        assert len(calls) == 2, calls
        # a refusal carries its HTTP status, so a connector tells a request that is gone from other trouble
        adapters.urllib.request.urlopen = failing(urllib.error.HTTPError(url, 404, "not found", {}, None))
        try:
            adapters.request("GET", url)
            raise AssertionError("a 404 must be a Problem")
        except Problem as exc:
            assert exc.status == 404 and "was refused (404)" in str(exc), exc

        # a result as a data address that holds no base64 file: a Problem make can report, never a traceback
        for bad_data in ("data:image/png;base64,abc", "data:image/png;base64", "data:image/png;base64,"):
            try:
                adapters.save_output({"url": bad_data}, work / "stills" / "st-s01-02-1")
                raise AssertionError(f"{bad_data} must be refused")
            except Problem as exc:
                assert "data address" in str(exc), exc
        good = adapters.save_output({"url": "data:image/png;base64,iVBORw0KGgo="}, work / "stills" / "st-s01-03-1")
        assert good.name == "st-s01-03-1.png" and good.read_bytes() == b"\x89PNG\r\n\x1a\n", good

        # a result's file ending: letters and digits only, else the connector's own, else the download's type
        got = []
        adapters.download = lambda url, dest, headers=None, secret=None: got.append(dest) or dest
        stem = work / "stills" / "st-s01-01-1"
        adapters.save_output({"url": "https://cdn.example.invalid/a/b.png?sig=1"}, stem)
        adapters.save_output({"url": "https://cdn.example.invalid/a/b.p:ng", "ext": ".png"}, stem)
        adapters.save_output({"url": "https://cdn.example.invalid/a/file"}, stem)
        assert [p.name for p in got] == ["st-s01-01-1.png", "st-s01-01-1.png", "st-s01-01-1"], got
        written = adapters.save_output({"data": b"\x89PNG", "ext": ".png:Zone.Identifier"}, stem)
        assert written.name == "st-s01-01-1.bin" and written.read_bytes() == b"\x89PNG", written
        assert adapters.save_output({"data": b"x", "ext": ".WEBP"}, stem).name == "st-s01-01-1.webp"
    finally:
        adapters.urllib.request.urlopen, adapters.time.sleep = real_open, real_sleep
        adapters.platform.system, adapters.download = real_system, real_download
        fixtures.cleanup(work)
    assert Path(adapters.__file__).is_file()
