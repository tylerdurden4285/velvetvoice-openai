import numpy as np
import pytest
from fastapi.testclient import TestClient

import server


class FakeEngine:
    voices = ["anna", "george"]

    def __init__(self):
        self.calls = []

    def synthesize(self, text, voice):
        self.calls.append((text, voice))
        t = np.linspace(0, 1, 24000, dtype=np.float32)
        return 0.2 * np.sin(2 * np.pi * 440 * t).astype(np.float32), 24000


@pytest.fixture
def engine():
    return FakeEngine()


def make_client(engine, required_key=""):
    app = server.create_app(lambda: engine, required_key, "anna")
    return TestClient(app)


def post(client, **overrides):
    body = {"model": "tts-1", "input": "Hello there.", "voice": "george", **overrides}
    return client.post("/v1/audio/speech", json=body)


@pytest.mark.parametrize("fmt,media,magic", [
    ("mp3", "audio/mpeg", None),
    ("wav", "audio/wav", b"RIFF"),
    ("flac", "audio/flac", b"fLaC"),
    ("opus", "audio/ogg", b"OggS"),
    ("aac", "audio/aac", None),
    ("pcm", "audio/pcm", None),
])
def test_speech_formats(engine, fmt, media, magic):
    with make_client(engine) as client:
        r = post(client, response_format=fmt)
    assert r.status_code == 200
    assert r.headers["content-type"].startswith(media)
    assert len(r.content) > 100
    if magic:
        assert r.content.startswith(magic)


def test_pcm_is_24k_16bit(engine):
    with make_client(engine) as client:
        r = post(client, response_format="pcm")
    assert abs(len(r.content) - 24000 * 2) < 2000


def test_speed_shortens_audio(engine):
    with make_client(engine) as client:
        normal = post(client, response_format="pcm").content
        fast = post(client, response_format="pcm", speed=2.0).content
    assert len(fast) < len(normal) * 0.6


def test_openai_voice_maps_to_default(engine):
    with make_client(engine) as client:
        assert post(client, voice="alloy").status_code == 200
    assert engine.calls[-1] == ("Hello there.", "anna")


def test_unknown_voice_rejected(engine):
    with make_client(engine) as client:
        r = post(client, voice="../../etc/passwd")
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "invalid_voice"


def test_bad_format_rejected(engine):
    with make_client(engine) as client:
        assert post(client, response_format="xyz").status_code == 400


def test_input_limits(engine):
    with make_client(engine) as client:
        assert post(client, input="").status_code == 422
        assert post(client, input="a" * 4097).status_code == 422
        assert post(client, speed=5).status_code == 422


def test_api_key_required_when_set(engine):
    with make_client(engine, required_key="test-key") as client:
        assert post(client).status_code == 401
        ok = client.post(
            "/v1/audio/speech",
            json={"input": "Hi.", "voice": "anna"},
            headers={"Authorization": "Bearer test-key"},
        )
        assert ok.status_code == 200


def test_models_and_voices(engine):
    with make_client(engine) as client:
        assert "tts-1" in [m["id"] for m in client.get("/v1/models").json()["data"]]
        assert "george" in client.get("/v1/audio/voices").json()["voices"]
        assert client.get("/health").json() == {"status": "ok"}


def test_web_ui_served_without_key(engine):
    with make_client(engine, required_key="test-key") as client:
        r = client.get("/")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/html")
    assert "v1/audio/speech" in r.text


def test_voices_list_aliases(engine):
    with make_client(engine) as client:
        data = client.get("/v1/audio/voices").json()
    assert "alloy" in data["aliases"]
    assert "anna" not in data["aliases"]


def test_atempo_chain():
    assert server.atempo_chain(1.5) == "atempo=1.5000"
    assert server.atempo_chain(4.0) == "atempo=2.0,atempo=2.0000"
    assert server.atempo_chain(0.25) == "atempo=0.5,atempo=0.5000"
