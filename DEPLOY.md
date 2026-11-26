# Vought public demo deployment

This is an isolated, open demo deployment of Vought. It contains no local SQLite database or `.env` file. Render's free filesystem is temporary, so demo-created courses can disappear after restarts or redeploys. Do not use this public demo for private notes or important data.

## Deploy

1. Publish this folder as a new public GitHub repository.
2. In Render, choose **New → Blueprint** and select that repository.
3. Deploy the `render.yaml` blueprint. Render will assign a public `onrender.com` URL.

The demo intentionally has no YouTube API key and no Ollama connection. Single-video URLs still work, but playlist expansion and local AI are unavailable in the hosted demo.
