# Vought Open Source — Local AI Guide

This edition is designed around local processes. The default learning workflow does not send transcripts, notes or questions to a hosted AI provider.

## 1. How the local AI request travels

```text
Browser (127.0.0.1:8765)
  -> Vought Python backend
      -> Ollama local API (127.0.0.1:11434)
          -> selected model already installed on this computer
      <- generated response
  <- browser renders response
```

The frontend does not call Ollama directly. It calls Vought's same-origin backend; the backend calls the configured local Ollama address. The default address is `http://127.0.0.1:11434`.

## 2. Install and start Ollama

1. Install Ollama from <https://ollama.com/download>.
2. Start the Ollama application. If the service is not running, start it from a terminal with `ollama serve`.
3. Download a model. A reasonable first model to try is:

   ```bash
   ollama pull qwen3:4b
   ```

4. See installed models:

   ```bash
   ollama list
   ```

5. Start Vought and open **Settings & integrations**. Refresh the Ollama connection, choose an installed model, and save it.

You can also try `gemma3:4b`, `qwen3:8b`, or `llama3.2:3b`. The best choice depends on available memory, CPU/GPU, context length and your quality/speed preference. Model weights are downloaded separately and can occupy several gigabytes. Check each model's licence before redistribution or commercial use.

## 3. Configure local model behaviour

Optional `.env` settings:

```env
OLLAMA_URL=http://127.0.0.1:11434
OLLAMA_MODEL=
OLLAMA_NUM_CTX=8192
OLLAMA_TIMEOUT=240
```

- `OLLAMA_MODEL`: optional default model name. The model selected in Settings is saved in `data/settings.json`.
- `OLLAMA_NUM_CTX`: requested context length. Reduce it (for example, to `4096`) if your device runs out of memory; increase only when the model and hardware can support it.
- `OLLAMA_TIMEOUT`: generation timeout in seconds.

## 4. What uses Ollama

- **Study Kit:** calls the local `/api/generate` endpoint to create a lesson summary, concepts, flashcards and MCQs from the imported transcript.
- **Ask local AI:** calls the local `/api/chat` endpoint with the current lesson transcript, notes and recent browser-session turns. It is instructed to stay grounded in the supplied source and admit when the source does not answer.
- **Offline fallback:** if Ollama is not available, the app can still create a clearly labelled extractive draft. That fallback is not an LLM and should be reviewed.

The AI output can be wrong. Check generated explanations and questions against the original lesson and source transcript.

## 5. Optional local speech-to-text

The core app accepts VTT, SRT and plain text. For a media file already stored on your computer, an optional command-line tool can generate captions with faster-whisper:

```bash
python -m pip install -r requirements-transcription.txt
python tools/transcribe_local_media.py "/path/to/recording.mp4" --model base --device cpu --format vtt
```

For Hindi or Marathi, use `--language hi` or `--language mr`; omit the option for language detection. Import the generated `.vtt` file into the lesson.

The first use downloads the selected Whisper model weights. Subsequent transcription is local. A compatible NVIDIA GPU can be used with `--device cuda --compute-type float16` when the required CUDA/cuDNN runtime is installed. The CPU default uses `int8`.

This tool only processes a file you already have. It does not download YouTube videos or use a cloud transcription service. Respect the source's copyright and permissions.

## 6. What still needs internet

- First-time download of Ollama model weights.
- YouTube video playback through the official embedded player.
- Optional official YouTube Data API calls for playlist expansion and enriched metadata.
- Installing the optional faster-whisper package and its first model download.

After the model is installed, the AI inference itself is local. To use individual video URLs without a YouTube API key, add them directly; playlist expansion and metadata enrichment require the optional official API key.

## 7. Data and privacy

- SQLite learning database: `data/loomlearn.sqlite3`.
- Local preferences/model choice: `data/settings.json`.
- Backups: use **Settings & integrations → Export full backup**.
- Ollama prompts are sent to the configured Ollama server. Keep the default loopback address unless you intentionally manage another trusted local machine.
- Do not expose Vought's Python server to the public internet. This edition does not include multi-user authentication or remote-access hardening.
- Local files are not encrypted by Vought. Use your device's disk encryption and protect exported backups.
