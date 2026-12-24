# Station Agent Trainer

Hands-free voice role-play for NYC Subway Station Agents. You are the agent at the booth; an AI plays the
customer. When it ends you get coaching: what you missed, what to say instead and what to ask. No scores.

```bash
scripts/start.sh --open      # → http://127.0.0.1:8100
scripts/stop.sh              # also clears this run's logs
```

## How a session works
1. Pick a card or **Random customer**. The customer starts talking right away.
2. Just speak. A short pause ends your turn. Or set **Settings → Microphone → Booth button** and hold the on-screen
   button (or space bar) to talk, with your voice amplified like a booth speaker.
3. The app decides when it ends: the key steps are covered, the talk stops moving forward, you say goodbye, or the
   length limit is reached (Settings). **End conversation** stops it any time; 90 s of silence also ends it.
4. **Coaching notes** appear automatically.

Conversations are held in memory only and vanish when the app closes.

## Adding scenarios
- **In the app:** *Add scenario* (stored in `config/my_scenarios.json`).
- **In a file:** add entries to `config/daily_scenarios.json`. A step starting with `!` is safety-critical.
- Built-in scenarios with live MTA data are in `backend/app/scenarios.py`.

New entries show up without a restart.

## Models (all local, not in this repository)
| Job | Model | Folder under `models/` |
|---|---|---|
| Customer, step tracking, coaching | Qwen3-4B-Instruct-2507-4bit (default) or Llama-3.2-3B-Instruct-4bit | `llm/` |
| Speech to text | whisper.cpp large-v3-turbo q5 | `whisper/` |
| Voice | Kokoro-82M | `tts/` |

Runs on Apple Silicon (MLX). Needs `brew install whisper-cpp`, Python 3.11 (`backend/requirements.lock`) and
`npm install` in `frontend/`. Only the MTA alert, elevator and arrival feeds use the internet.

## Limits
Step tracking and coaching come from a 4B model and can be wrong, including invented details. This is practice
support, not official NYCT procedure.

## Deploy to Modal

The web app runs on a CPU container with Kokoro-82M and a Whisper fallback. During a hosted session,
CUDA Whisper large-v3-turbo uses the same GPU as the conversation model. Hosted voice turns use one
request for transcription, reply generation and playback audio.
Llama 3.2 3B Instruct and Qwen3-4B-Instruct-2507 run on a separate CUDA worker using Q4_K_M GGUFs
and llama.cpp. Change models in Settings. The worker loads one model at a time.
The GPU starts when you open a role-play and can scale to zero after 60 seconds without requests.
The session starts when the model is ready. Browsing the scenario list uses only the CPU backend. The CPU container can scale
to zero after 180 seconds, even with the trainer home page left open. Settings and custom scenarios are saved in a Modal Volume. Active conversations
are held in the web process and end if that process restarts. The hosted trainer is intended for one user.

Built with Llama. [Llama 3.2 Community License](https://huggingface.co/meta-llama/Llama-3.2-3B-Instruct/blob/main/LICENSE).

From this folder, with Python 3.11 and an authenticated Modal CLI for the target workspace:

```bash
python3.11 -m pip install modal==1.7.1
modal setup
modal secret create --env main --from-json data/modal-login.json station-agent-trainer-web
modal deploy --env main modal_deploy.py
```

On a fresh setup, create a private `data/modal-login.json` with keys `STATION_AGENT_USERNAME`
and `STATION_AGENT_PASSWORD`, using a long random password and file mode 0600. Create the Modal Secret
once. The Cloudflare Worker uses these credentials to access the Modal origin. The default GPU is L4.
To seed a new cloud deployment with existing preferences, run
`modal volume put --env main station-agent-trainer-state data/settings.json /settings.json` before opening the site.
To deploy to a T4 instead, run `STATION_AGENT_GPU=T4 modal deploy --env main modal_deploy.py`.

Modal's [official MCP endpoint](https://modal.com/docs/guide/mcp) is `https://mcp.modal.com/mcp`.
Register it with `codex mcp add modal --url https://mcp.modal.com/mcp`. If Codex cannot register
an OAuth client with Modal, use the authenticated Modal CLI commands above.

## Host the frontend on Cloudflare

The Worker serves the Vite build and forwards same-origin API requests to the Modal HTTPS origin.
The Cloudflare site is public and opens without a password. The Worker authenticates to Modal using
its secrets, and the direct Modal URL still requires authentication. Microphone audio is sent to
Modal for transcription.
The Worker does not cache trainer responses.

```bash
npm --prefix frontend ci
npm --prefix frontend run build -- --outDir ../run/cloudflare-dist --emptyOutDir
npx wrangler@4.177.0 deploy --var MODAL_ORIGIN:https://YOUR-TRAINER.modal.run --secrets-file data/modal-login.json
```

Use the actual Modal URL from `modal deploy` as `MODAL_ORIGIN`. Run the commands with an authenticated
Wrangler profile for the Cloudflare account you want to use. The local launcher continues to use the
Apple MLX models in `models/`.
