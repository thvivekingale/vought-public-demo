# Security notes

This is a single-user local application, not a public service.

- Keep the server bound to `127.0.0.1`.
- Do not port-forward it, expose it on a LAN, or deploy it as-is on a public host.
- Do not enable browser CORS or bind Ollama to a public interface for normal usage.
- Keep `.env`, `data/`, backups and transcripts private.
- The local database is not encrypted by the application. Device-level encryption is recommended.
- Ollama requests should remain on the loopback interface. The app does not send the lesson tutor prompt to a cloud API.
- YouTube playback is a browser-to-YouTube connection; review YouTube's own privacy and terms notices.

For responsible reports, disclose only the minimum reproduction details needed. Do not attach passwords, private transcripts, account tokens or model files.
