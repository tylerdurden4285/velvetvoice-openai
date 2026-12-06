# velvetvoice-openai

An OpenAI-compatible text-to-speech server for [VelvetVoice](https://github.com/ysharma3501/VelvetVoice). Any app that speaks to OpenAI's `/v1/audio/speech` endpoint can use VelvetVoice instead by changing its base URL. It runs on CPU; no GPU needed.

## Web UI

Open `http://127.0.0.1:8890/` in a browser to type text, pick a voice, set the speed and format, then play or download the result. The page needs no build step or extra packages. If `VELVET_API_KEY` is set, enter the key under "API key" on the page; it stays in that browser tab only.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/` | Web UI |
| POST | `/v1/audio/speech` | Generate speech (OpenAI request format) |
| GET | `/v1/audio/voices` | List available voices |
| GET | `/v1/models` | List accepted model names |
| GET | `/health` | Liveness check |

Request fields follow OpenAI: `model`, `input` (up to 4096 characters), `voice`, `response_format` (`mp3`, `opus`, `aac`, `flac`, `wav`, `pcm`), and `speed` (0.25 to 4.0). The `model` field is accepted and ignored. `pcm` returns 24 kHz, 16-bit, mono, little-endian audio, as OpenAI does.

Voices are VelvetVoice's built-in characters (`anna`, `george`, `vera`, and others; see `/v1/audio/voices`). OpenAI voice names such as `alloy` or `nova` map to the default voice so existing clients work unchanged.

## Install

Requires Python 3.10+ and `ffmpeg` on the PATH.

```bash
git clone https://github.com/tylerdurden4285/velvetvoice-openai.git
cd velvetvoice-openai
python3 -m venv venv
./venv/bin/pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu
./venv/bin/pip install -r requirements.txt
cp .env.example .env
./start.sh
```

Skip the CPU-only torch line if you have an NVIDIA GPU and want the CUDA build. Model weights download from Hugging Face on first start into `./velvet_models`.

## Configuration

Settings live in `.env` (see `.env.example`):

| Variable | Default | Meaning |
|---|---|---|
| `VELVET_HOST` | `127.0.0.1` | Bind address |
| `VELVET_PORT` | `8890` | Port |
| `VELVET_BUNDLE` | `small` | `small` or `mini` |
| `VELVET_CODEC` | `48k` | `48k` or `24k` |
| `VELVET_CPU_THREADS` | `4` | CPU threads for inference |
| `VELVET_DEFAULT_VOICE` | `anna` | Voice used for OpenAI voice names |
| `VELVET_VENV` | `./venv` | Python environment with `velvet_tts` installed |
| `VELVET_API_KEY` | empty | When set, requests need `Authorization: Bearer <key>` |

## Usage

```bash
curl http://127.0.0.1:8890/v1/audio/speech \
  -H "Content-Type: application/json" \
  -d '{"model": "tts-1", "voice": "anna", "input": "Hello from VelvetVoice."}' \
  -o hello.mp3
```

With the OpenAI Python client:

```python
from openai import OpenAI

client = OpenAI(base_url="http://127.0.0.1:8890/v1", api_key="unused")
client.audio.speech.create(
    model="tts-1", voice="george", input="Hello from VelvetVoice."
).write_to_file("hello.mp3")
```

## Run as a service

`velvetvoice-openai.service.example` is a systemd user unit. Copy it to `~/.config/systemd/user/velvetvoice-openai.service`, fix the path, then run `systemctl --user enable --now velvetvoice-openai`.

## Tests

```bash
./venv/bin/pip install pytest httpx
PYTHONPATH=. ./venv/bin/python -m pytest tests
```

The tests use a fake engine, so they run without downloading the model.

## Credits

- [VelvetVoice](https://github.com/ysharma3501/VelvetVoice) by Yatharth Sharma: code under Apache 2.0, model weights under CC-BY-4.0. This project contains no VelvetVoice code or weights; it installs VelvetVoice as a dependency.

## License

Apache 2.0. See `LICENSE`.
