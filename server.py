"""OpenAI-compatible speech endpoint for VelvetVoice."""

import os
import subprocess
import threading
from contextlib import asynccontextmanager
from typing import Callable, Optional

import numpy as np
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field

MAX_INPUT_CHARS = 4096
WEB_UI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "index.html")
OPENAI_VOICES = (
    "alloy", "ash", "ballad", "coral", "echo", "fable",
    "onyx", "nova", "sage", "shimmer", "verse",
)
FORMATS = {
    "mp3": ("audio/mpeg", ["-f", "mp3", "-c:a", "libmp3lame", "-b:a", "128k"]),
    "opus": ("audio/ogg", ["-f", "ogg", "-c:a", "libopus", "-b:a", "64k"]),
    "aac": ("audio/aac", ["-f", "adts", "-c:a", "aac", "-b:a", "128k"]),
    "flac": ("audio/flac", ["-f", "flac"]),
    "wav": ("audio/wav", ["-f", "wav", "-c:a", "pcm_s16le"]),
    "pcm": ("audio/pcm", ["-f", "s16le", "-c:a", "pcm_s16le", "-ar", "24000"]),
}


class SpeechRequest(BaseModel):
    model: str = "tts-1"
    input: str = Field(min_length=1, max_length=MAX_INPUT_CHARS)
    voice: str
    response_format: str = "mp3"
    speed: float = Field(default=1.0, ge=0.25, le=4.0)
    instructions: Optional[str] = None


class Engine:
    """Loads VelvetVoice once and serializes generation on a single model."""

    def __init__(self, bundle: str, codec: str, cpu_threads: int, cache_dir: str):
        from velvet_tts import VelvetVoice

        self._velvet = VelvetVoice(
            load_mode="tts",
            bundle=bundle,
            codec=codec,
            device="cpu",
            cpu_threads=cpu_threads,
            cache_dir=cache_dir,
        )
        self._lock = threading.Lock()

    @property
    def voices(self) -> list[str]:
        return sorted(self._velvet.tts._bundle_data["voices"].keys())

    def synthesize(self, text: str, voice: str) -> tuple[np.ndarray, int]:
        with self._lock:
            self._velvet.tts.use_voice(voice)
            result = self._velvet.tts.generate([text])
        return result.waveforms[0].numpy().astype(np.float32), result.sample_rate


def atempo_chain(speed: float) -> str:
    """ffmpeg atempo accepts 0.5-2.0 per stage, so chain stages for wider speeds."""
    stages = []
    while speed > 2.0:
        stages.append("atempo=2.0")
        speed /= 2.0
    while speed < 0.5:
        stages.append("atempo=0.5")
        speed /= 0.5
    stages.append(f"atempo={speed:.4f}")
    return ",".join(stages)


def encode(audio: np.ndarray, sample_rate: int, fmt: str, speed: float) -> bytes:
    _, codec_args = FORMATS[fmt]
    cmd = [
        "ffmpeg", "-hide_banner", "-loglevel", "error",
        "-f", "f32le", "-ar", str(sample_rate), "-ac", "1", "-i", "pipe:0",
    ]
    if speed != 1.0:
        cmd += ["-filter:a", atempo_chain(speed)]
    cmd += codec_args + ["pipe:1"]
    proc = subprocess.run(cmd, input=audio.tobytes(), capture_output=True, timeout=120)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.decode(errors="replace").strip())
    return proc.stdout


def openai_error(status: int, message: str, code: str) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={"error": {"message": message, "type": "invalid_request_error", "code": code}},
    )


def create_app(engine_factory: Callable[[], Engine], api_key: str, default_voice: str) -> FastAPI:
    state: dict = {}

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        get_engine()
        yield

    app = FastAPI(title="VelvetVoice OpenAI API", lifespan=lifespan)

    def get_engine() -> Engine:
        if "engine" not in state:
            state["engine"] = engine_factory()
        return state["engine"]

    def check_key(authorization: Optional[str] = Header(default=None)) -> None:
        if api_key and authorization != f"Bearer {api_key}":
            raise HTTPException(status_code=401, detail="Invalid API key")

    @app.get("/", include_in_schema=False)
    def web_ui() -> FileResponse:
        return FileResponse(WEB_UI)

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.get("/v1/models", dependencies=[Depends(check_key)])
    def models() -> dict:
        ids = ("tts-1", "tts-1-hd", "gpt-4o-mini-tts", "velvetvoice")
        return {"object": "list", "data": [{"id": i, "object": "model", "owned_by": "velvetvoice"} for i in ids]}

    @app.get("/v1/audio/voices", dependencies=[Depends(check_key)])
    def voices() -> dict:
        return {
            "voices": get_engine().voices + list(OPENAI_VOICES),
            "aliases": list(OPENAI_VOICES),
            "default": default_voice,
        }

    @app.post("/v1/audio/speech", dependencies=[Depends(check_key)])
    def speech(req: SpeechRequest) -> Response:
        if req.response_format not in FORMATS:
            return openai_error(400, f"Unsupported response_format '{req.response_format}'", "invalid_format")
        engine = get_engine()
        voice = default_voice if req.voice in OPENAI_VOICES else req.voice
        if voice not in engine.voices:
            return openai_error(400, f"Unknown voice '{req.voice}'", "invalid_voice")
        audio, sample_rate = engine.synthesize(req.input, voice)
        body = encode(audio, sample_rate, req.response_format, req.speed)
        return Response(content=body, media_type=FORMATS[req.response_format][0])

    return app


def build_from_env() -> FastAPI:
    bundle = os.environ.get("VELVET_BUNDLE", "small")
    codec = os.environ.get("VELVET_CODEC", "48k")
    threads = int(os.environ.get("VELVET_CPU_THREADS", "4"))
    cache_dir = os.environ.get("VELVET_CACHE_DIR", os.path.join(os.path.dirname(__file__), "velvet_models"))
    return create_app(
        engine_factory=lambda: Engine(bundle, codec, threads, cache_dir),
        api_key=os.environ.get("VELVET_API_KEY", ""),
        default_voice=os.environ.get("VELVET_DEFAULT_VOICE", "anna"),
    )


app = build_from_env()
