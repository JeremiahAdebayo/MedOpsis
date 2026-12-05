# MedOpsis AI avatar worker

The worker in `ai_video_call/` connects MedOpsis's LiveKit room to the existing
real-time voice and Beyond Presence avatar pipeline:

1. Deepgram transcribes multilingual microphone audio.
2. The LangGraph workflow uses Gemini to generate informational health
   responses.
3. Cartesia synthesizes the response.
4. Silero VAD and LiveKit's multilingual turn detector manage conversation
   timing.
5. Beyond Presence publishes the speaking avatar into the LiveKit room.

The existing interview-specific questions, company-PDF retrieval, and answer
recording have been removed from the workflow so the agent behaves as a
health-information assistant. This worker is an isolated UV project; the
FastAPI backend continues to use pip.

## Requirements

- Python 3.12 and `uv`
- Credentials for LiveKit, Gemini, Deepgram, Cartesia, and Beyond Presence
- The backend and agent must use the same LiveKit project

Create `ai_services/ai_video_call/.env.local` with these settings:

```dotenv
LIVEKIT_URL=wss://your-livekit-project
LIVEKIT_API_KEY=your_livekit_api_key
LIVEKIT_API_SECRET=your_livekit_api_secret
GEMINI_API_KEY=your_google_ai_studio_api_key
DEEPGRAM_API_KEY=your_deepgram_api_key
CARTESIA_API_KEY=your_cartesia_api_key
BEY_API_KEY=your_beyond_presence_api_key
```

Keep the file private and do not commit real credentials. The backend separately
needs the same `LIVEKIT_URL`, `LIVEKIT_API_KEY`, and `LIVEKIT_API_SECRET` in the
repository-root `.env` to create room tokens and dispatch the worker.

## Start the demo

Install the pinned agent environment and model assets:

```powershell
cd ai_services\ai_video_call
uv sync
uv run python agent.py download-files
```

Start the worker and leave it running:

```powershell
uv run python agent.py dev
```

The worker registers as `medopsis-avatar`. Start the MedOpsis FastAPI backend
and frontend in separate terminals, sign in, and open the **AI Avatar
Consultation** page. Starting a consultation creates a room and explicitly
dispatches this named worker.

If UV or Python reports a missing dependency, run `uv sync` from
`ai_services\ai_video_call`. Do not install the agent packages into the
backend's pip environment.
