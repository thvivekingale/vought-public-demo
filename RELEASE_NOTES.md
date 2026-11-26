# Vought Open Source 1.0.0-local — Release Notes

- Separate local-only edition; the LIVE Cloudflare deployment is not included.
- Local SQLite persistence for courses, lessons, transcripts, notes, study kits and progress.
- Ollama model discovery, selection, local study-kit generation and local lesson tutor.
- Clear extractive fallback when Ollama is unavailable.
- Optional faster-whisper CLI for local media transcription to VTT/SRT.
- No cloud AI provider clients, OAuth, remote database, remote font CDN or analytics SDK.
- MIT application licence; model weights and third-party dependencies retain their own licences.
- 17 automated tests pass; Python compilation and frontend JavaScript syntax checks pass.

Browser-based visual QA and Lighthouse have not been run in this environment.
