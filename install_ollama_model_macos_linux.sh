#!/usr/bin/env sh
set -eu
if ! command -v ollama >/dev/null 2>&1; then
  echo "Ollama is not installed. Install it from https://ollama.com/download" >&2
  exit 1
fi
echo "Downloading Qwen3 4B. This uses local disk space and compute, not a paid AI API."
ollama pull qwen3:4b
