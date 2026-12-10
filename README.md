# velvetvoice-openai

An OpenAI-compatible text-to-speech server for [VelvetVoice](https://github.com/ysharma3501/VelvetVoice), with a small web page for trying it in a browser. Any app that talks to OpenAI's `/v1/audio/speech` endpoint can use VelvetVoice instead by changing its base URL. It runs on CPU, so no GPU is needed.

## Contents

- [Hardware](#hardware)
- [Quick start with Docker](#quick-start-with-docker)
- [Web UI](#web-ui)
- [Using the API](#using-the-api)
- [Configuration](#configuration)
- [Reaching it from other devices](#reaching-it-from-other-devices)
- [Install without Docker](#install-without-docker)
- [Run as a systemd service](#run-as-a-systemd-service)
- [Updating](#updating)
- [Troubleshooting](#troubleshooting)
- [Tests](#tests)
- [Credits](#credits)

## Hardware

- The Docker image runs on the CPU only. It has been tested on x86-64 Linux. It may build on 64-bit ARM boards, but that is untested.
- It needs about 3 GB of disk space, about 1 GB of free memory and at least 2 CPU cores for comfortable speed. More cores make generation faster.
- To use an NVIDIA GPU, follow [Install without Docker](#install-without-docker) with the CUDA build of PyTorch.

## Quick start with Docker

You need Docker with the Compose plugin.

```bash
git clone https://github.com/tylerdurden4285/velvetvoice-openai.git
cd velvetvoice-openai
cp .env.example .env
docker compose up -d --build
```

The first build downloads Python, CPU-only PyTorch and VelvetVoice, which takes a few minutes and makes an image of about 2.5 GB. On the first start the server downloads the model weights (about 270 MB) from Hugging Face into a Docker volume named `velvet_models`, so later starts are fast and work offline.

Watch it start, then open the web page:

```bash
docker compose logs -f        # wait for "Application startup complete"
docker compose ps             # STATUS shows "healthy" once ready
```

Open `http://127.0.0.1:8890/` in a browser on the same computer.

The container listens only on `127.0.0.1` by default, uses up to 2 CPU cores and 2 GB of memory, and runs as a non-root user. Change the limits with `VELVET_CPUS` and `VELVET_MEMORY` in `.env` to suit your machine (`nproc` shows how many cores you have). Docker refuses to start the container if `VELVET_CPUS` is higher than your core count.

## Web UI

The page at `/` lets you type text, pick a voice, set the speed and format, then play or download the result. It shows how long the clip is and how long it took to make. Press Ctrl + Enter in the text box to generate.

If the server has `VELVET_API_KEY` set, open "API key" on the page and paste the key. The page keeps it only for that browser tab.

The page is a single HTML file (`static/index.html`) with no build step and no outside scripts, fonts or trackers.

## Using the API

| Method | Path | Purpose |
|---|---|---|
| GET | `/` | Web UI |
| POST | `/v1/audio/speech` | Generate speech (OpenAI request format) |
| GET | `/v1/audio/voices` | List available voices |
| GET | `/v1/models` | List accepted model names |
| GET | `/health` | Liveness check (never needs a key) |

Request fields follow OpenAI:

| Field | Required | Values |
|---|---|---|
| `input` | yes | Text, 1 to 4096 characters. Long text is split into sentences and joined. |
| `voice` | yes | A VelvetVoice voice, or an OpenAI voice name |
| `model` | no | Accepted and ignored (`tts-1`, `tts-1-hd`, `gpt-4o-mini-tts`, `velvetvoice`) |
| `response_format` | no | `mp3` (default), `opus`, `aac`, `flac`, `wav`, `pcm` |
| `speed` | no | 0.25 to 4.0, default 1.0 |

`pcm` returns raw 24 kHz, 16-bit, mono, little-endian audio, as OpenAI does. Errors use OpenAI's shape: `{"error": {"message", "type", "code"}}`.

### Voices

VelvetVoice ships 27 voices: alba, anna, azelma, bill_boerst, caro_davy, charles, cosette, daan, eponine, estelle, eve, fantine, george, giovanni, jane, javert, jean, juergen, lola, marius, mary, michael, paul, peter_yearsley, rafael, stuart_bell and vera. `GET /v1/audio/voices` returns the current list.

OpenAI voice names (`alloy`, `ash`, `ballad`, `coral`, `echo`, `fable`, `onyx`, `nova`, `sage`, `shimmer`, `verse`) all use the default voice, so existing OpenAI clients work without changes. Change the default with `VELVET_DEFAULT_VOICE`.

### curl

```bash
curl http://127.0.0.1:8890/v1/audio/speech \
  -H "Content-Type: application/json" \
  -d '{"model": "tts-1", "voice": "anna", "input": "Hello from VelvetVoice."}' \
  -o hello.mp3
```

Add `-H "Authorization: Bearer <your key>"` when `VELVET_API_KEY` is set.

### OpenAI Python client

```python
from openai import OpenAI

client = OpenAI(base_url="http://127.0.0.1:8890/v1", api_key="unused")
client.audio.speech.create(
    model="tts-1", voice="george", input="Hello from VelvetVoice."
).write_to_file("hello.mp3")
```

### Other apps

Apps with an "OpenAI TTS" option, such as Open WebUI or Home Assistant's OpenAI TTS integrations, need three settings:

- Base URL: `http://<server>:8890/v1`
- API key: your `VELVET_API_KEY`, or any text if none is set
- Voice: any name from the voice list

If the app runs in Docker on the same machine, `127.0.0.1` points at the app's own container. Use the host's address, or put both containers on one Docker network and use `http://velvetvoice-openai:8890/v1`.

## Configuration

Settings live in `.env`. Copy `.env.example` to start. Restart after changes (`docker compose up -d`).

| Variable | Default | Meaning |
|---|---|---|
| `VELVET_BIND` | `127.0.0.1` | Docker only: host address the port is published on. `0.0.0.0` opens it to your network. |
| `VELVET_PORT` | `8890` | Port on the host |
| `VELVET_HOST` | `127.0.0.1` | `start.sh` only: address the server binds to |
| `VELVET_BUNDLE` | `small` | Model size: `small` or `mini` (faster, lower quality) |
| `VELVET_CODEC` | `48k` | Audio decoder: `48k` or `24k` |
| `VELVET_CPU_THREADS` | `2` | CPU threads for generation. Keep at or below `VELVET_CPUS`. |
| `VELVET_CPUS` | `2` | Docker only: CPU cores the container may use. Keep at or below your core count. |
| `VELVET_MEMORY` | `2g` | Docker only: memory cap for the container |
| `VELVET_DEFAULT_VOICE` | `anna` | Voice used when a client asks for an OpenAI voice name |
| `VELVET_API_KEY` | empty | When set, API calls need `Authorization: Bearer <key>` |
| `VELVET_VENV` | `./venv` | `start.sh` only: Python environment with VelvetVoice installed |
| `VELVET_CACHE_DIR` | `./velvet_models` | Where model weights are stored |

The server handles one generation at a time and queues the rest. Hugging Face telemetry is turned off in the Docker setup. After the first download you can add `HF_HUB_OFFLINE=1` to `.env` so the server never contacts Hugging Face again.

## Reaching it from other devices

By default only the computer running the server can open it. There are two ways to change that.

1. Publish it on your network: set `VELVET_BIND=0.0.0.0` in `.env` and run `docker compose up -d`. Anyone on that network can then reach `http://<server-ip>:8890/`, so set `VELVET_API_KEY` as well.
2. Keep it bound to `127.0.0.1` and put an HTTPS reverse proxy or a private VPN (Caddy, nginx, Tailscale and similar) in front of port 8890. The web page uses relative paths, so it works behind a proxy on any port or path.

Do not expose it to the open internet without an API key.

## Install without Docker

You need Python 3.10 or newer and `ffmpeg` on the PATH.

```bash
git clone https://github.com/tylerdurden4285/velvetvoice-openai.git
cd velvetvoice-openai
python3 -m venv venv
./venv/bin/pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu
./venv/bin/pip install -r requirements.txt
cp .env.example .env
./start.sh
```

Skip the CPU-only torch line if you have an NVIDIA GPU and want the CUDA build. Model weights download into `./velvet_models` on the first start.

## Run as a systemd service

`velvetvoice-openai.service.example` is a systemd user unit for the non-Docker install. Copy it to `~/.config/systemd/user/velvetvoice-openai.service`, change the path to where you cloned the repo, then run:

```bash
systemctl --user daemon-reload
systemctl --user enable --now velvetvoice-openai
journalctl --user -u velvetvoice-openai -f
```

## Updating

```bash
git pull
docker compose up -d --build
```

The model weights stay in the `velvet_models` volume.

### VelvetVoice version

VelvetVoice is locked to commit [`5207936`](https://github.com/ysharma3501/VelvetVoice/commit/5207936520146cd2501cfb238fc994652a57f8fc) in `requirements.txt`, so a change upstream never reaches your install by surprise. Updating this project does not move you past that commit unless the lock itself has moved.

### Trying the latest VelvetVoice (at your own risk)

Newer versions are untested with this server and may break it.

1. In `requirements.txt`, delete the `@5207936...` part at the end of the `velvet_tts` line, leaving `.git` as the end. To try one particular version instead, replace the long code after `@` with that commit's.
2. Reinstall.

   With Docker:

   ```bash
   docker compose build --no-cache
   docker compose up -d
   ```

   Without Docker, then restart the server:

   ```bash
   ./venv/bin/pip install --force-reinstall --no-deps "$(grep '^velvet_tts' requirements.txt)"
   ./venv/bin/pip install -r requirements.txt
   ```

3. Generate a short clip to check it still works.

To go back to the locked version, run `git checkout requirements.txt` and repeat step 2.

## Troubleshooting

- The page says "Could not load voices": the model is still loading. Wait until `docker compose ps` shows "healthy", then reload the page.
- The page says "This server needs an API key": open "API key" on the page and enter `VELVET_API_KEY` from `.env`.
- Port 8890 is already in use: set another `VELVET_PORT` in `.env` and run `docker compose up -d`.
- The first start fails while downloading weights: the container needs to reach `huggingface.co` once. Check your network or proxy, then run `docker compose restart`.
- The container restarts with exit code 137: it ran out of memory. Raise `VELVET_MEMORY` in `.env` or use `VELVET_BUNDLE=mini`.
- Generation is slow: raise `VELVET_CPU_THREADS` and `VELVET_CPUS` together, up to your number of physical cores, or use `VELVET_BUNDLE=mini`.
- Another container cannot reach `127.0.0.1:8890`: see [Other apps](#other-apps).
- The container will not start and Docker says the range of CPUs is too small: lower `VELVET_CPUS` in `.env` to your core count or below.
- To see errors, run `docker compose logs --tail 100`.

## Tests

```bash
./venv/bin/pip install pytest httpx
PYTHONPATH=. ./venv/bin/python -m pytest tests
```

The tests use a fake engine, so they run without downloading the model.

## Credits

[VelvetVoice](https://github.com/ysharma3501/VelvetVoice) by Yatharth Sharma: code under Apache 2.0, model weights under CC-BY-4.0. This project contains no VelvetVoice code or weights; it installs VelvetVoice as a dependency and downloads the weights from Hugging Face on first start.

## License

Apache 2.0. See `LICENSE`.
