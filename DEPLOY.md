# Vought public demo deployment

This folder builds Vought's open demo on Render. The hosted demo is a shared, unauthenticated workspace; anyone with the link can view and change its data. Do not enter private information. Render's free filesystem is temporary, so demo data may disappear on restarts, spin-downs or redeploys.

## Deploy

1. In Render, choose **New → Web Service** and select **Public Git Repository**.
2. Enter `https://github.com/thvivekingale/vought-public-demo.git`.
3. Use Python, branch `main`, build command `pip install -r requirements.txt`, and start command `python -u server.py`.
4. Choose the Free instance plan, set region as desired, and set `HOST=0.0.0.0`.

The hosted demo intentionally has no YouTube API key and no Ollama connection. Single-video imports work; playlist expansion and local AI are unavailable.
