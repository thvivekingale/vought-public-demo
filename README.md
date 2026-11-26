# Vought Open Source

## Public demo

Try the hosted [Vought Public Demo](https://vought-public-demo.onrender.com/). It is a shared, unauthenticated workspace: anyone with the link can view and edit its course data. Do not enter private information. Render's free filesystem is temporary, so demo data can be reset.

**A local-first learning workspace.** Turn videos and playlists you choose into courses, keep transcripts and notes beside each lesson, generate study kits with Ollama, ask questions with a private local tutor, and practise with flashcards.

Vought runs on your computer using Python and SQLite. Ollama is optional; no hosted AI API or cloud account is required.

## Start on Windows

1. Install Python 3.10 or newer.
2. Optional: install Ollama and run `ollama pull qwen3:4b` for local AI features.
3. Double-click `run_windows.bat`.
4. Open <http://127.0.0.1:8765>.

macOS/Linux: run `./run_macos_linux.sh` from this folder. The core app uses only Python's standard library.

Your course data is stored locally under `data/`. Use Settings → Export full backup before moving or updating the app. The local single-user server is intended for localhost use; do not expose it directly to the public internet.

See [`docs/LOCAL_AI_GUIDE.md`](docs/LOCAL_AI_GUIDE.md) for Ollama setup and [`docs/USER_FLOWS.md`](docs/USER_FLOWS.md) for the learning journeys.

The application code is released under the MIT licence. Third-party software, models and YouTube content have their own terms.
