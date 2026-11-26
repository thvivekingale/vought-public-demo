# Vought Open Source — Architecture

## Runtime topology

```text
Browser (localhost:8765)
  ├── HTML / CSS / vanilla JavaScript served from ./static
  └── same-origin JSON API
        ↓
Python 3 standard-library HTTP server
  ├── Course / chapter / lesson service
  ├── Transcript parser (VTT / SRT / plain text)
  ├── Study-pack service
  │     ├── Ollama /api/generate (local model)
  │     └── extractive offline fallback
  ├── Local tutor
  │     └── Ollama /api/chat (lesson transcript + notes)
  ├── Optional YouTube Data API adapter
  ├── Optional local faster-whisper CLI (local media -> VTT/SRT)
  └── SQLite persistence (./data/loomlearn.sqlite3)
```

## Trust and network boundaries

- The Python server binds to `127.0.0.1` by default.
- Ollama is called at `http://127.0.0.1:11434` by default. The UI can select only a model returned by Ollama's `/api/tags` endpoint.
- The application does not include Gemini, Groq, Cloudflare Workers AI, remote embeddings, cloud sync, analytics or hosted authentication.
- YouTube embeds and optional YouTube Data API requests are the only normal external content integrations.
- Model weights are installed separately by the user through Ollama. They are not bundled in the source archive.

## Persistence model

`courses` owns a collection of `chapters`; `chapters` own `lessons`. Lessons contain video identifiers, transcript text and timestamp segments, personal notes, progress fields, and a JSON study-pack payload. The settings JSON stores the selected local Ollama model and is not part of the exportable learning backup.

The backup API exports learning records. The local model preference is small and can be re-selected in Settings after restoring the library.

## AI behaviour

### Study kit

The study-pack generator sends the lesson transcript to Ollama's local `/api/generate` endpoint using JSON output mode. The response is normalized before it is saved. If Ollama is unreachable or returns unusable output, the app creates an explicitly labelled `offline-extractive` draft.

### Lesson tutor

The tutor requires a non-empty transcript. It sends the current lesson transcript, lesson notes, recent in-memory chat turns and question to Ollama `/api/chat`. System instructions tell the model to stay within the supplied source and say when the source does not answer. Output is still model-generated and must be checked against the source.

Tutor conversation history currently lives in the browser session only; it is not stored as a separate SQLite conversation log.

## Optional local speech-to-text

`tools/transcribe_local_media.py` uses faster-whisper to process a media file already present on the computer and writes VTT/SRT captions. It is an optional dependency and is not imported by the main server. The user imports the output through the normal lesson transcript flow. It does not download YouTube media or call a hosted transcription API.

## YouTube boundaries

- Single video links and multiple video URLs can be imported without metadata API calls. Without the API key, titles may be unverified placeholders and can be renamed by the user.
- Public playlist expansion and enriched title/description/duration metadata require the user's optional official YouTube Data API v3 key.
- Video content is streamed by the official embedded player.
- Caption download is not assumed. The user supplies transcript text or VTT/SRT captions they are allowed to use.

## Operational safeguards

- Do not set `HOST=0.0.0.0` for casual use. This application does not provide multi-user authentication, CSRF protection or remote access hardening.
- Keep `.env`, `data/`, API keys and personal backups out of Git.
- Keep model files under Ollama's own model directory; do not copy model weights into this repository.
- Back up `data/loomlearn.sqlite3` and keep backups private.
