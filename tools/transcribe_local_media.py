#!/usr/bin/env python3
"""Transcribe a user-owned local audio/video file with faster-whisper.

This tool never downloads YouTube videos or fetches remote media. The source
file must already exist on the user's computer. The resulting VTT/SRT can be
imported into Vought's lesson transcript panel.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Iterable


def timestamp(seconds: float, *, srt: bool = False) -> str:
    millis = max(0, round(float(seconds) * 1000))
    hours, remainder = divmod(millis, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, ms = divmod(remainder, 1000)
    separator = "," if srt else "."
    return f"{hours:02d}:{minutes:02d}:{secs:02d}{separator}{ms:03d}"


def write_captions(segments: Iterable[object], output: Path, fmt: str) -> list[Path]:
    rows = []
    for segment in segments:
        text = " ".join(str(getattr(segment, "text", "")).split())
        if not text:
            continue
        start = float(getattr(segment, "start", 0.0))
        end = max(start, float(getattr(segment, "end", start)))
        rows.append((start, end, text))

    written: list[Path] = []
    formats = ("vtt", "srt") if fmt == "both" else (fmt,)
    for kind in formats:
        target = output.with_suffix(f".{kind}")
        with target.open("w", encoding="utf-8", newline="\n") as handle:
            if kind == "vtt":
                handle.write("WEBVTT\n\n")
                for start, end, text in rows:
                    handle.write(f"{timestamp(start)} --> {timestamp(end)}\n{text}\n\n")
            else:
                for index, (start, end, text) in enumerate(rows, 1):
                    handle.write(f"{index}\n{timestamp(start, srt=True)} --> {timestamp(end, srt=True)}\n{text}\n\n")
        written.append(target)
    return written


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create VTT/SRT captions from a local media file with faster-whisper."
    )
    parser.add_argument("media", type=Path, help="Existing local audio/video file")
    parser.add_argument("--model", default="base", help="Whisper model size/name (default: base)")
    parser.add_argument("--device", choices=("cpu", "cuda", "auto"), default="cpu")
    parser.add_argument("--compute-type", default=None, help="For example int8 (CPU) or float16 (CUDA)")
    parser.add_argument("--language", default=None, help="Language code such as en, hi, mr; omit to detect")
    parser.add_argument("--format", choices=("vtt", "srt", "both"), default="vtt")
    parser.add_argument("--output", type=Path, default=None, help="Output path without extension")
    parser.add_argument("--beam-size", type=int, default=5)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    source = args.media.expanduser().resolve()
    if not source.is_file():
        print(f"Error: media file not found: {source}", file=sys.stderr)
        return 2

    try:
        from faster_whisper import WhisperModel
    except ImportError:
        print(
            "faster-whisper is not installed. Run: python -m pip install -r requirements-transcription.txt",
            file=sys.stderr,
        )
        return 2

    compute_type = args.compute_type or ("float16" if args.device == "cuda" else "int8")
    output = (args.output or source.with_name(source.stem + ".transcript")).expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)

    print(f"Loading faster-whisper model '{args.model}' ({args.device}/{compute_type})...")
    print("The model may download once on first use. Transcription runs locally afterwards.")
    try:
        model = WhisperModel(args.model, device=args.device, compute_type=compute_type)
        segments, info = model.transcribe(
            str(source),
            language=args.language,
            beam_size=max(1, min(10, args.beam_size)),
            vad_filter=True,
        )
        # Consume the generator while the model is alive.
        materialized = list(segments)
        outputs = write_captions(materialized, output, args.format)
    except Exception as exc:  # surface decoder/model errors with an actionable message
        print(f"Transcription failed: {exc}", file=sys.stderr)
        return 1

    language = getattr(info, "language", "unknown")
    duration = getattr(info, "duration", 0.0) or 0.0
    print(f"Detected language: {language}; duration: {duration:.1f}s; segments: {len(materialized)}")
    for item in outputs:
        print(f"Created: {item}")
    print("Import the generated VTT/SRT into the matching Vought lesson.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
