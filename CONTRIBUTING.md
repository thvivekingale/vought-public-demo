# Contributing

1. Keep the default app dependency-free (Python standard library + browser-native JS).
2. Keep the local edition independent of the Cloudflare LIVE edition.
3. Do not add remote AI APIs, analytics, tracking pixels or required cloud accounts.
4. Keep the server bound to `127.0.0.1` by default.
5. Add or update tests for backend changes. Use local mock servers rather than external APIs in unit tests.
6. Clearly label heuristic fallback output; do not call it LLM-generated.
7. Preserve YouTube's official embed path and do not add undocumented transcript scraping.
8. Never commit `.env`, SQLite data, personal transcripts, private notes, model weights or exported backups.

Run:

```bash
python -m unittest discover -s tests -v
python -m py_compile server.py
node --check static/app.js
```

## Fonts and assets

The UI uses a font stack that can pick up locally installed OCR-A / Eurostile / Share Tech Mono faces. Do not commit font files unless their licence explicitly permits redistribution. System fallbacks keep the app usable without fetching Google Fonts.
