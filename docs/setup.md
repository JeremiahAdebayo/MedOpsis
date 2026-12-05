# Backend setup

The backend uses FastAPI and SQLite. Run the commands below from the repository
root unless a command explicitly changes into `backend`.

## Requirements

- Python 3.10 or newer
- pip

## Create and activate a virtual environment

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

On macOS or Linux, activate it with:

```bash
source .venv/bin/activate
```

## Install dependencies

With the virtual environment active and the current directory set to `backend`:

```bash
python -m pip install -r requirements.txt
```

## Configure environment variables

From the `backend` directory, copy the root example and update values as
needed:

```powershell
Copy-Item ..\.env.example ..\.env
```

The backend loads `.env` from the repository root. Keep real API keys and
secrets out of version control. `DATABASE_URL` defaults to
`sqlite:///./medopsis.db`, which stores the SQLite database in the current
working directory. Set `SECRET_KEY` to a random secret before using
authentication. You can generate one with:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Set `GEMINI_API_KEY` to a Google AI Studio API key to use medical chat.
`GEMINI_MODEL` defaults to `gemini-3.6-flash` and can be changed to another
model available to your API key. Live voice uses `GEMINI_LIVE_MODEL`, which
defaults to the stable `gemini-3.8-live` model. The backend connects to the
Gemini Live API using its required `v1beta` API version.

English voice uses Gemini Live. Yoruba (`yo`), Hausa (`ha`), and Igbo (`ig`)
voice require a YarnGPT API key in `YARNGPT_API_KEY`; `YARNGPT_BASE_URL`
defaults to `https://api.yarngpt.ai`. These languages use YarnGPT for speech
recognition and synthesis, with Gemini providing the medical response. If the
YarnGPT key is not configured, English voice remains available but the other
voice languages return a configuration error. Optional `YARNGPT_VOICE_YO`,
`YARNGPT_VOICE_HA`, and `YARNGPT_VOICE_IG` values can select a voice only after
you verify its identifier in the YarnGPT voice catalogue; otherwise leave them
blank and the provider default is used. The catalogue API requires an
authenticated request, and no language-specific voice IDs are preconfigured.
Verify both the [YarnGPT voice catalogue and ASR language metadata](https://yarngpt.ai/api-docs)
with your account before relying on language-specific voice availability or
transcription quality.

The AI avatar consultation also needs `LIVEKIT_URL`, `LIVEKIT_API_KEY`, and
`LIVEKIT_API_SECRET` in the repository-root `.env` used by the backend. Keep
these values private. The avatar worker uses the same LiveKit project and also
needs its provider credentials in `ai_services/ai_video_call/.env.local`; see
the [avatar worker setup](../ai_services/README.md). The worker has its own UV
environment and does not change the backend's pip environment.

## Run the backend

From the `backend` directory with the virtual environment active:

```bash
python -m uvicorn app.main:app --reload
```

The API is available at `http://127.0.0.1:8000`. Check that it is running at
`http://127.0.0.1:8000/api/health`.

## Authentication

- `POST /api/auth/signup` creates an account.
- `POST /api/auth/login` returns a bearer access token (valid for 60 minutes).
- `GET /api/auth/me` returns the current user; send the token in an
  `Authorization: Bearer <token>` header.
- `POST /api/auth/logout` returns a confirmation. Tokens are stateless and
  are not revoked by this endpoint; the frontend must remove its locally
  stored token when logging out.
- `POST /api/chat` sends an authenticated text question to Gemini. Supported
  language identifiers are `en`, `yo`, `ha`, and `ig`. Messages and responses
  are stored in SQLite and associated with the authenticated user.
- `/ws/voice` provides authenticated voice conversations. Send
  `{"type":"auth","token":"USER_JWT"}` first, then optionally configure
  `{"type":"configure","language":"yo"}` (`en`, `yo`, `ha`, or `ig`; omitted
  defaults to English). For Yoruba, Hausa, and Igbo, each
  `{"type":"start_turn"}` opens a fresh YarnGPT ASR connection; wait for
  `turn_started`, stream even-sized mono PCM s16le frames at 16 kHz (maximum
  65,536 bytes per frame), and finish with `{"type":"end_turn"}`. The backend
  sends audio at playback pace and honors the limits YarnGPT reports. After
  `audio_end`, a new turn may begin while the application WebSocket remains
  open. English retains Gemini Live and returns 24 kHz PCM; YarnGPT TTS
  announces its actual output sample rate in `audio_start`. See
  [API documentation](./api_documentation.md) for the protocol details.

Check Google's [Gemini 3.8 Live model documentation](https://ai.google.dev/gemini-api/docs/models/gemini-3.8-live)
for availability and model lifecycle updates before deployment.

Run the automated backend tests from the `backend` directory after installing
the test dependencies:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest
```

## Run the frontend

From `frontend`, install the Node dependencies and start Vite:

```powershell
npm install
npm run dev
```

The frontend uses `VITE_API_URL` for the FastAPI base URL and defaults to
`http://localhost:8000`.