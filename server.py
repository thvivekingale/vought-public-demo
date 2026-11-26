#!/usr/bin/env python3
"""Vought — local-first YouTube-to-course learning workspace.

No third-party Python packages are required. YouTube metadata uses the official
YouTube Data API when YOUTUBE_API_KEY is configured. Video playback stays in
YouTube's official iframe player. Optional AI calls a local Ollama server.
"""
from __future__ import annotations

import json
import mimetypes
import os
import re
import sqlite3
import threading
import uuid
import webbrowser
from datetime import datetime, timezone, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
DATA = ROOT / "data"
DB_PATH = DATA / "loomlearn.sqlite3"
HOST = os.environ.get("HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", "8765"))
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "")
YOUTUBE_API_KEY = os.environ.get("YOUTUBE_API_KEY", "")
MAX_BODY = 12 * 1024 * 1024
OLLAMA_NUM_CTX = int(os.environ.get("OLLAMA_NUM_CTX", "8192"))
OLLAMA_TIMEOUT = int(os.environ.get("OLLAMA_TIMEOUT", "240"))
SETTINGS_PATH = DATA / "settings.json"
DB_LOCK = threading.RLock()


def load_dotenv() -> None:
    global YOUTUBE_API_KEY, OLLAMA_URL, OLLAMA_MODEL, HOST, PORT, OLLAMA_NUM_CTX, OLLAMA_TIMEOUT
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip().strip('"').strip("'")
        if key.strip() not in os.environ:
            os.environ[key.strip()] = value
    YOUTUBE_API_KEY = os.environ.get("YOUTUBE_API_KEY", YOUTUBE_API_KEY)
    OLLAMA_URL = os.environ.get("OLLAMA_URL", OLLAMA_URL).rstrip("/")
    OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", OLLAMA_MODEL)
    HOST = os.environ.get("HOST", HOST)
    PORT = int(os.environ.get("PORT", PORT))
    OLLAMA_NUM_CTX = max(2048, min(32768, int(os.environ.get("OLLAMA_NUM_CTX", OLLAMA_NUM_CTX))))
    OLLAMA_TIMEOUT = max(30, min(900, int(os.environ.get("OLLAMA_TIMEOUT", OLLAMA_TIMEOUT))))


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def local_settings() -> dict:
    """Read small local preferences. This file never leaves the user's machine."""
    try:
        data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def selected_ollama_model() -> str:
    configured = str(local_settings().get("ollama_model") or "").strip()
    return configured or OLLAMA_MODEL.strip()


def save_ollama_model(model: str) -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    settings = local_settings()
    settings["ollama_model"] = model
    temporary = SETTINGS_PATH.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(settings, indent=2), encoding="utf-8")
    temporary.replace(SETTINGS_PATH)


def db() -> sqlite3.Connection:
    DATA.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    with DB_LOCK:
        conn = db()
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS courses (
            id TEXT PRIMARY KEY, title TEXT NOT NULL, goal TEXT DEFAULT '', level TEXT DEFAULT 'Beginner',
            description TEXT DEFAULT '', source_url TEXT DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS chapters (
            id TEXT PRIMARY KEY, course_id TEXT NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
            title TEXT NOT NULL, order_index INTEGER NOT NULL DEFAULT 0, playlist_id TEXT DEFAULT '', metadata_fetched_at TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS lessons (
            id TEXT PRIMARY KEY, chapter_id TEXT NOT NULL REFERENCES chapters(id) ON DELETE CASCADE,
            title TEXT NOT NULL, video_id TEXT DEFAULT '', url TEXT DEFAULT '', duration_seconds INTEGER DEFAULT 0,
            description TEXT DEFAULT '', transcript_text TEXT DEFAULT '', transcript_segments TEXT DEFAULT '[]',
            transcript_source TEXT DEFAULT '', notes TEXT DEFAULT '', completed INTEGER DEFAULT 0,
            progress_seconds INTEGER DEFAULT 0, study_pack TEXT DEFAULT '{}', order_index INTEGER DEFAULT 0,
            metadata_fetched_at TEXT DEFAULT '', source_status TEXT DEFAULT 'available', title_source TEXT DEFAULT 'user', created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_chapters_course ON chapters(course_id, order_index);
        CREATE INDEX IF NOT EXISTS idx_lessons_chapter ON lessons(chapter_id, order_index);
        CREATE INDEX IF NOT EXISTS idx_lessons_completed ON lessons(completed);
        """)
        # Lightweight migrations keep existing local workspaces compatible.
        chapter_columns = {row[1] for row in conn.execute("PRAGMA table_info(chapters)").fetchall()}
        if "playlist_id" not in chapter_columns:
            conn.execute("ALTER TABLE chapters ADD COLUMN playlist_id TEXT DEFAULT ''")
        if "metadata_fetched_at" not in chapter_columns:
            conn.execute("ALTER TABLE chapters ADD COLUMN metadata_fetched_at TEXT DEFAULT ''")
        lesson_columns = {row[1] for row in conn.execute("PRAGMA table_info(lessons)").fetchall()}
        if "metadata_fetched_at" not in lesson_columns:
            conn.execute("ALTER TABLE lessons ADD COLUMN metadata_fetched_at TEXT DEFAULT ''")
        if "source_status" not in lesson_columns:
            conn.execute("ALTER TABLE lessons ADD COLUMN source_status TEXT DEFAULT 'available'")
        if "title_source" not in lesson_columns:
            conn.execute("ALTER TABLE lessons ADD COLUMN title_source TEXT DEFAULT 'user'")
        conn.commit()
        conn.close()


def youtube_ids(source: str) -> dict:
    """Parse a video or playlist URL without fetching it."""
    raw = (source or "").strip()
    if not raw:
        raise ValueError("Enter a YouTube video or playlist URL.")
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", raw):
        return {"video_id": raw, "playlist_id": ""}
    parsed = urlparse(raw if "://" in raw else "https://" + raw)
    host = parsed.netloc.lower().split(":")[0]
    if host not in {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be", "www.youtu.be"}:
        raise ValueError(f"That does not look like a YouTube URL: {raw}")
    qs = parse_qs(parsed.query)
    playlist_id = (qs.get("list") or [""])[0]
    video_id = ""
    if host.endswith("youtu.be"):
        video_id = parsed.path.strip("/").split("/")[0]
    elif parsed.path == "/watch":
        video_id = (qs.get("v") or [""])[0]
    else:
        parts = [p for p in parsed.path.split("/") if p]
        if len(parts) >= 2 and parts[0] in {"embed", "shorts", "live", "v"}:
            video_id = parts[1]
    if video_id and not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
        raise ValueError(f"Could not read a valid video ID from: {raw}")
    if playlist_id and not re.fullmatch(r"[A-Za-z0-9_-]{10,80}", playlist_id):
        raise ValueError("The playlist ID in that URL looks invalid.")
    if not video_id and not playlist_id:
        raise ValueError(f"Could not find a video or playlist ID in: {raw}")
    return {"video_id": video_id, "playlist_id": playlist_id}


def yt_api(endpoint: str, params: dict) -> dict:
    if not YOUTUBE_API_KEY:
        raise RuntimeError("A YouTube Data API key is not configured. Add YOUTUBE_API_KEY to .env to import playlist contents.")
    from urllib.parse import urlencode
    query = dict(params)
    query["key"] = YOUTUBE_API_KEY
    url = f"https://www.googleapis.com/youtube/v3/{endpoint}?{urlencode(query)}"
    req = Request(url, headers={"Accept": "application/json", "User-Agent": "Vought-local/1.0"})
    try:
        with urlopen(req, timeout=18) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        detail = ""
        try:
            detail = json.loads(exc.read().decode("utf-8")).get("error", {}).get("message", "")
        except Exception:
            pass
        raise RuntimeError(f"YouTube API error ({exc.code}): {detail or exc.reason}") from exc
    except URLError as exc:
        raise RuntimeError(f"Could not reach YouTube: {exc.reason}") from exc
    return payload


def iso_duration_seconds(value: str) -> int:
    match = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", value or "")
    if not match:
        return 0
    h, m, s = (int(part or 0) for part in match.groups())
    return h * 3600 + m * 60 + s


def fetch_playlist(playlist_id: str) -> tuple[str, list[dict]]:
    playlist_name = "Imported playlist"
    try:
        meta = yt_api("playlists", {"part": "snippet", "id": playlist_id, "maxResults": 1})
        if meta.get("items"):
            playlist_name = meta["items"][0].get("snippet", {}).get("title") or playlist_name
    except Exception:
        # A missing playlist title should not block item import.
        pass
    ids: list[str] = []
    next_token = None
    page_count = 0
    while page_count < 10:  # limit accidental huge imports; 500 items per playlist
        params = {"part": "snippet,contentDetails", "playlistId": playlist_id, "maxResults": 50}
        if next_token:
            params["pageToken"] = next_token
        page = yt_api("playlistItems", params)
        for item in page.get("items", []):
            video_id = item.get("contentDetails", {}).get("videoId") or item.get("snippet", {}).get("resourceId", {}).get("videoId")
            if video_id and video_id not in ids:
                ids.append(video_id)
        next_token = page.get("nextPageToken")
        page_count += 1
        if not next_token:
            break
    if not ids:
        return playlist_name, []
    videos: dict[str, dict] = {}
    for start in range(0, len(ids), 50):
        payload = yt_api("videos", {"part": "snippet,contentDetails", "id": ",".join(ids[start:start + 50]), "maxResults": 50})
        for item in payload.get("items", []):
            snippet = item.get("snippet", {})
            details = item.get("contentDetails", {})
            videos[item["id"]] = {
                "video_id": item["id"], "title": snippet.get("title") or "YouTube lesson",
                "description": (snippet.get("description") or "")[:4000],
                "duration_seconds": iso_duration_seconds(details.get("duration", "")),
                "url": f"https://www.youtube.com/watch?v={item['id']}", "metadata_fetched_at": now_iso(), "source_status": "available", "title_source": "youtube",
            }
    # Keep playlist ordering, and preserve inaccessible/deleted placeholders.
    records = []
    for video_id in ids:
        records.append(videos.get(video_id) or {
            "video_id": video_id, "title": "Unavailable or removed video", "description": "This playlist item could not be resolved by the YouTube Data API.",
            "duration_seconds": 0, "url": f"https://www.youtube.com/watch?v={video_id}", "metadata_fetched_at": now_iso(), "source_status": "unavailable", "title_source": "user",
        })
    return playlist_name, records


def fetch_video(video_id: str) -> dict:
    if YOUTUBE_API_KEY:
        try:
            payload = yt_api("videos", {"part": "snippet,contentDetails", "id": video_id, "maxResults": 1})
            if payload.get("items"):
                item = payload["items"][0]
                snippet, details = item.get("snippet", {}), item.get("contentDetails", {})
                return {
                    "video_id": video_id, "title": snippet.get("title") or f"Video {video_id}",
                    "description": (snippet.get("description") or "")[:4000],
                    "duration_seconds": iso_duration_seconds(details.get("duration", "")),
                    "url": f"https://www.youtube.com/watch?v={video_id}", "metadata_fetched_at": now_iso(), "source_status": "available", "title_source": "youtube",
                }
            return {"video_id": video_id, "title": f"Video unavailable · {video_id}", "description": "This video was not returned by the YouTube Data API. It may be private, removed, or unavailable.", "duration_seconds": 0, "url": f"https://www.youtube.com/watch?v={video_id}", "metadata_fetched_at": now_iso(), "source_status": "unavailable", "title_source": "user"}
        except RuntimeError:
            # Preserve the video import path if metadata quota/network access fails.
            pass
    return {"video_id": video_id, "title": f"YouTube lesson · {video_id}", "description": "", "duration_seconds": 0, "url": f"https://www.youtube.com/watch?v={video_id}", "metadata_fetched_at": "", "source_status": "unverified", "title_source": "user"}


def expire_youtube_metadata(force: bool = False) -> None:
    """Refresh API metadata or remove it after 30 days, per YouTube developer policy.

    Only fields returned by the Data API are expired. User notes, transcripts,
    progress, video IDs, and locally-authored course names remain untouched.
    """
    cutoff = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat(timespec="seconds")
    with DB_LOCK:
        conn = db()
        stale_lessons = conn.execute("SELECT id,video_id FROM lessons WHERE metadata_fetched_at<>'' AND metadata_fetched_at<?", (cutoff,)).fetchall()
        stale_chapters = conn.execute("SELECT id,playlist_id FROM chapters WHERE metadata_fetched_at<>'' AND metadata_fetched_at<?", (cutoff,)).fetchall()
        conn.close()
    if not stale_lessons and not stale_chapters:
        return
    refreshed_videos: dict[str, dict] = {}
    if YOUTUBE_API_KEY:
        video_ids = list(dict.fromkeys(row["video_id"] for row in stale_lessons if row["video_id"]))
        try:
            for start in range(0, len(video_ids), 50):
                batch = video_ids[start:start + 50]
                payload = yt_api("videos", {"part": "snippet,contentDetails", "id": ",".join(batch), "maxResults": 50})
                for item in payload.get("items", []):
                    snippet, details = item.get("snippet", {}), item.get("contentDetails", {})
                    refreshed_videos[item["id"]] = {"title": snippet.get("title") or f"YouTube lesson · {item['id']}",
                        "description": (snippet.get("description") or "")[:4000], "duration": iso_duration_seconds(details.get("duration", ""))}
        except Exception:
            # If an API refresh fails, discard stale API-derived metadata below.
            refreshed_videos = {}
    with DB_LOCK:
        conn = db()
        for row in stale_lessons:
            video_id = row["video_id"]
            fresh = refreshed_videos.get(video_id)
            if fresh:
                conn.execute("UPDATE lessons SET title=CASE WHEN title_source='youtube' THEN ? ELSE title END,description=?,duration_seconds=?,metadata_fetched_at=?,source_status='available' WHERE id=?",
                    (fresh["title"], fresh["description"], fresh["duration"], now_iso(), row["id"]))
            else:
                conn.execute("UPDATE lessons SET title=CASE WHEN title_source='youtube' THEN ? ELSE title END,description='',duration_seconds=0,metadata_fetched_at='',source_status='unverified' WHERE id=?",
                    ((f"YouTube lesson · {video_id}" if video_id else "Lesson"), row["id"]))
        for row in stale_chapters:
            conn.execute("UPDATE chapters SET title='Imported playlist',metadata_fetched_at='' WHERE id=?", (row["id"],))
        conn.commit()
        conn.close()


def parse_transcript(raw_text: str) -> tuple[str, list[dict]]:
    text = (raw_text or "").replace("\ufeff", "").strip()
    if not text:
        raise ValueError("The transcript is empty.")
    segments: list[dict] = []
    blocks = re.split(r"\n\s*\n", text)
    timestamp_re = re.compile(r"(?:(\d{1,2}):)?(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(?:(?:\d{1,2}:)?\d{2}:\d{2}[,.]\d{3})")
    for block in blocks:
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if not lines:
            continue
        if lines[0].upper().startswith("WEBVTT") or lines[0].startswith("NOTE"):
            continue
        start = None
        text_lines = []
        for line in lines:
            m = timestamp_re.search(line)
            if m:
                h, minute, second, milli = m.groups()
                start = int(h or 0) * 3600 + int(minute) * 60 + int(second) + int(milli) / 1000
                continue
            if re.fullmatch(r"\d+", line):
                continue
            if "-->" in line:
                continue
            cleaned = re.sub(r"<[^>]+>", "", line)
            cleaned = re.sub(r"&(?:amp|lt|gt|quot|#39);", " ", cleaned).strip()
            if cleaned:
                text_lines.append(cleaned)
        if text_lines:
            seg_text = " ".join(text_lines)
            segments.append({"start": round(start, 2) if start is not None else None, "text": seg_text})
    if not segments:
        clean = re.sub(r"<[^>]+>", "", text)
        clean = re.sub(r"\s+", " ", clean).strip()
        segments = [{"start": None, "text": clean}]
    normalized = "\n".join(seg["text"] for seg in segments)
    return normalized, segments


def sentence_list(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+|\n+", text)
    return [p.strip() for p in parts if len(p.strip().split()) >= 5]


def offline_study_pack(text: str) -> dict:
    """Transparent extractive fallback; not presented as LLM-generated."""
    sentences = sentence_list(text)
    if not sentences:
        sentences = [text[:420]] if text else []
    summary_sentences = sentences[:5]
    words = re.findall(r"[A-Za-z][A-Za-z0-9_-]{3,}", text.lower())
    stop = set("about above after again against all also am an and any are as at be because been before being between both but by can could did do does doing down during each few for from further had has have having he her here hers herself him himself his how i if in into is it its itself just me more most my myself no nor not of off on once only or other our ours ourselves out over own same she should so some such than that the their theirs them themselves then there these they this those through to too under until up very was we were what when where which while who whom why will with you your yours yourself yourselves lesson course video today use using".split())
    freq: dict[str, int] = {}
    for word in words:
        if word not in stop and len(word) > 3:
            freq[word] = freq.get(word, 0) + 1
    terms = sorted(freq, key=lambda w: (-freq[w], w))[:8]
    key_terms = []
    for term in terms:
        definition = next((s for s in sentences if re.search(rf"\b{re.escape(term)}\b", s, re.I)), f"A recurring term in this lesson: {term}.")
        key_terms.append({"term": term.title(), "definition": definition[:300]})
    flashcards = []
    for item in key_terms[:6]:
        flashcards.append({"front": f"What does “{item['term']}” mean in this lesson?", "back": item["definition"]})
    # Small knowledge-check generated from source sentences, clearly labeled as a basic fallback.
    quiz = []
    for index, sentence in enumerate(sentences[:3]):
        words_in = [w for w in re.findall(r"[A-Za-z][A-Za-z0-9_-]{4,}", sentence) if w.lower() not in stop]
        if words_in:
            answer = max(words_in, key=len)
            question = re.sub(rf"\b{re.escape(answer)}\b", "________", sentence, count=1, flags=re.I)
            options = [answer, "Not stated in the transcript", "An unrelated supporting detail", "A different topic"]
            quiz.append({"question": question, "options": options, "answer_index": 0, "explanation": sentence})
    return {
        "summary": " ".join(summary_sentences)[:1800] or "Add a transcript to build a lesson summary.",
        "key_terms": key_terms,
        "flashcards": flashcards,
        "quiz": quiz,
        "chapters": [],
        "generation_mode": "offline-extractive",
        "generation_label": "Offline study pack · extractive draft",
    }


def ollama_models() -> list[str]:
    """Return models already installed in the user's local Ollama runtime."""
    try:
        req = Request(f"{OLLAMA_URL}/api/tags", headers={"Accept": "application/json"})
        with urlopen(req, timeout=2.5) as response:
            data = json.loads(response.read().decode("utf-8"))
        return [m.get("name", "") for m in data.get("models", []) if m.get("name")]
    except Exception:
        return []


def ollama_version() -> str:
    try:
        req = Request(f"{OLLAMA_URL}/api/version", headers={"Accept": "application/json"})
        with urlopen(req, timeout=1.5) as response:
            data = json.loads(response.read().decode("utf-8"))
        return str(data.get("version") or "Connected")
    except Exception:
        return "Not detected"


def choose_ollama_model(models: list[str]) -> str:
    selected = selected_ollama_model()
    if selected and selected in models:
        return selected
    preferences = ("qwen3:4b", "gemma3:4b", "qwen2.5:3b", "llama3.2:3b", "phi4-mini")
    for preferred in preferences:
        match = next((item for item in models if item == preferred or item.startswith(preferred + "-")), None)
        if match:
            return match
    return models[0] if models else ""


def ollama_study_pack(text: str) -> dict | None:
    models = ollama_models()
    if not models:
        return None
    model = choose_ollama_model(models)
    transcript = text[:18000]
    prompt = f'''You are a careful learning designer. Use ONLY the transcript below. Do not invent facts. Return valid JSON and no markdown with this schema:
{{"summary":"string","key_terms":[{{"term":"string","definition":"string"}}],"flashcards":[{{"front":"string","back":"string"}}],"quiz":[{{"question":"string","options":["A","B","C","D"],"answer_index":0,"explanation":"string"}}],"chapters":[{{"title":"string","start_seconds":null,"concepts":["string"]}}]}}
Create 4-8 concise key terms, 4-8 flashcards, 3-5 multiple-choice questions. For chapters, propose 2-5 semantic sections; use null for timestamps unless the transcript clearly includes timestamp cues. Keep questions answerable from the transcript. Avoid filler.
TRANSCRIPT:\n{transcript}'''
    body = json.dumps({"model": model, "prompt": prompt, "stream": False, "format": "json",
                       "options": {"temperature": 0.2, "num_ctx": OLLAMA_NUM_CTX, "num_predict": 2200}}).encode()
    req = Request(f"{OLLAMA_URL}/api/generate", data=body, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urlopen(req, timeout=OLLAMA_TIMEOUT) as response:
            payload = json.loads(response.read().decode("utf-8"))
        result = json.loads(payload.get("response", "{}"))
        if not isinstance(result, dict):
            return None
        result.setdefault("summary", "")
        result.setdefault("key_terms", [])
        result.setdefault("flashcards", [])
        result.setdefault("quiz", [])
        result.setdefault("chapters", [])
        # Normalize malformed model output before the client renders it.
        result["key_terms"] = [x for x in result["key_terms"] if isinstance(x, dict) and x.get("term") and x.get("definition")][:12]
        result["flashcards"] = [x for x in result["flashcards"] if isinstance(x, dict) and x.get("front") and x.get("back")][:12]
        normalized_quiz = []
        for q in result["quiz"]:
            if isinstance(q, dict) and q.get("question") and isinstance(q.get("options"), list) and len(q["options"]) >= 2:
                q["answer_index"] = max(0, min(int(q.get("answer_index", 0)), len(q["options"]) - 1))
                normalized_quiz.append(q)
        result["quiz"] = normalized_quiz[:10]
        result["generation_mode"] = "ollama"
        result["generation_label"] = f"Generated locally · {model}"
        return result
    except Exception:
        return None



def ollama_lesson_answer(title: str, transcript: str, notes: str, question: str, history: list[dict] | None = None) -> tuple[str, str]:
    models = ollama_models()
    if not models:
        raise RuntimeError("Ollama is not running or no local model is installed. Start Ollama and install a model first.")
    model = choose_ollama_model(models)
    source = transcript[:16000]
    context = f"LESSON: {title[:220]}\n\nTRANSCRIPT (the primary source):\n{source}"
    if notes.strip():
        context += f"\n\nSTUDENT NOTES (secondary context):\n{notes[:4000]}"
    messages = [
        {"role": "system", "content": "You are Vought's private local study tutor. Answer in the user's language. Use only the lesson transcript and notes supplied in this conversation. If the material does not answer the question, say that clearly and suggest what additional source is needed. Do not invent quotations, timestamps, facts, or citations. Explain difficult ideas step by step, use concise examples only when they are clearly marked as illustrative, and distinguish source facts from your own explanation."},
        {"role": "system", "content": context},
    ]
    for item in (history or [])[-8:]:
        role = item.get("role")
        content = str(item.get("content") or "").strip()[:2000]
        if role in {"user", "assistant"} and content:
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": question[:2000]})
    body = json.dumps({"model": model, "messages": messages, "stream": False,
                       "options": {"temperature": 0.25, "num_ctx": OLLAMA_NUM_CTX, "num_predict": 1200}}).encode()
    req = Request(f"{OLLAMA_URL}/api/chat", data=body, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urlopen(req, timeout=OLLAMA_TIMEOUT) as response:
            payload = json.loads(response.read().decode("utf-8"))
        answer = str((payload.get("message") or {}).get("content") or "").strip()
        if not answer:
            raise RuntimeError("The local model returned an empty response. Try again or select another model.")
        return answer[:12000], model
    except HTTPError as exc:
        detail = ""
        try:
            detail = json.loads(exc.read().decode("utf-8")).get("error", "")
        except Exception:
            pass
        raise RuntimeError(f"Ollama error ({exc.code}): {detail or exc.reason}") from exc
    except URLError as exc:
        raise RuntimeError(f"Could not connect to Ollama at {OLLAMA_URL}: {exc.reason}") from exc


def course_payload(conn: sqlite3.Connection, course_id: str) -> dict | None:
    row = conn.execute("SELECT * FROM courses WHERE id=?", (course_id,)).fetchone()
    if not row:
        return None
    course = dict(row)
    chapters = conn.execute("SELECT * FROM chapters WHERE course_id=? ORDER BY order_index", (course_id,)).fetchall()
    chapter_list = []
    total = 0
    done = 0
    seconds = 0
    for chapter in chapters:
        c = dict(chapter)
        lesson_rows = conn.execute("SELECT * FROM lessons WHERE chapter_id=? ORDER BY order_index", (c["id"],)).fetchall()
        c["lessons"] = []
        for lesson in lesson_rows:
            item = dict(lesson)
            item["completed"] = bool(item["completed"])
            item["transcript_segments"] = json.loads(item.get("transcript_segments") or "[]")
            item["study_pack"] = json.loads(item.get("study_pack") or "{}")
            c["lessons"].append(item)
            total += 1
            done += 1 if item["completed"] else 0
            seconds += int(item.get("progress_seconds") or 0)
        chapter_list.append(c)
    course["chapters"] = chapter_list
    course["lesson_count"] = total
    course["completed_count"] = done
    course["progress"] = round(done / total * 100) if total else 0
    course["study_seconds"] = seconds
    return course


def all_courses() -> list[dict]:
    with DB_LOCK:
        conn = db()
        ids = [r["id"] for r in conn.execute("SELECT id FROM courses ORDER BY updated_at DESC").fetchall()]
        result = [course_payload(conn, course_id) for course_id in ids]
        conn.close()
    return [c for c in result if c]


def dashboard_payload() -> dict:
    courses = all_courses()
    total_lessons = sum(c["lesson_count"] for c in courses)
    completed = sum(c["completed_count"] for c in courses)
    seconds = sum(c["study_seconds"] for c in courses)
    next_lesson = None
    for course in courses:
        for chapter in course["chapters"]:
            for lesson in chapter["lessons"]:
                if not lesson["completed"]:
                    next_lesson = {"course_id": course["id"], "course_title": course["title"], "chapter_title": chapter["title"], "lesson": lesson}
                    break
            if next_lesson:
                break
        if next_lesson:
            break
    return {
        "courses": courses,
        "stats": {"courses": len(courses), "lessons": total_lessons, "completed": completed,
                  "progress": round(completed / total_lessons * 100) if total_lessons else 0,
                  "study_hours": round(seconds / 3600, 1)},
        "continue_learning": next_lesson,
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "Vought-Open-Source/1.0"

    def log_message(self, fmt, *args):
        # Keep the local terminal concise.
        print(f"[{self.log_date_time_string()}] {args[0] if args else fmt}")

    def _headers(self, status=200, content_type="application/json; charset=utf-8", extra=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data: https://i.ytimg.com; frame-src https://www.youtube.com https://www.youtube-nocookie.com; connect-src 'self'; font-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'self'")
        if extra:
            for key, value in extra.items():
                self.send_header(key, value)
        self.end_headers()

    def _json(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._headers(status, extra={"Content-Length": str(len(body))})
        self.wfile.write(body)

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length > MAX_BODY:
            raise ValueError("Request is too large (maximum 12 MB).")
        raw = self.rfile.read(length) if length else b"{}"
        if self.headers.get("Content-Type", "").startswith("text/"):
            return {"text": raw.decode("utf-8", errors="replace")}
        try:
            return json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError("Request body must be valid JSON.") from exc

    def do_GET(self):
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        if path.startswith("/api/"):
            expire_youtube_metadata()
        if path == "/api/health":
            self._json({"ok": True, "app": "Vought", "youtube_api_configured": bool(YOUTUBE_API_KEY), "ollama_models": ollama_models()})
            return
        if path == "/api/dashboard":
            self._json(dashboard_payload())
            return
        if path == "/api/courses":
            self._json({"courses": all_courses()})
            return
        if path.startswith("/api/courses/"):
            course_id = path.rsplit("/", 1)[-1]
            with DB_LOCK:
                conn = db()
                payload = course_payload(conn, course_id)
                conn.close()
            if not payload:
                self._json({"error": "Course not found."}, 404)
            else:
                self._json({"course": payload})
            return
        if path == "/api/notes":
            with DB_LOCK:
                conn = db()
                rows = conn.execute("""SELECT l.id lesson_id,l.title lesson_title,l.notes,l.updated_at,
                    c.id course_id,c.title course_title,ch.title chapter_title
                    FROM lessons l JOIN chapters ch ON l.chapter_id=ch.id JOIN courses c ON ch.course_id=c.id
                    WHERE trim(l.notes)<>'' ORDER BY l.updated_at DESC""").fetchall()
                conn.close()
            self._json({"notes": [dict(r) for r in rows]})
            return
        if path == "/api/review":
            cards = []
            with DB_LOCK:
                conn = db()
                rows = conn.execute("""SELECT l.id lesson_id,l.title lesson_title,l.study_pack,c.id course_id,c.title course_title
                    FROM lessons l JOIN chapters ch ON l.chapter_id=ch.id JOIN courses c ON ch.course_id=c.id
                    WHERE l.study_pack<>'{}'""").fetchall()
                conn.close()
            for row in rows:
                pack = json.loads(row["study_pack"] or "{}")
                for idx, card in enumerate(pack.get("flashcards", [])):
                    if card.get("front") and card.get("back"):
                        cards.append({"id": f"{row['lesson_id']}-{idx}", "lesson_id": row["lesson_id"], "lesson_title": row["lesson_title"],
                                      "course_id": row["course_id"], "course_title": row["course_title"], "front": card["front"], "back": card["back"]})
            self._json({"cards": cards})
            return
        if path == "/api/settings":
            models = ollama_models()
            version = ollama_version() if models else "Not detected"
            self._json({"local_only": True, "youtube_api_configured": bool(YOUTUBE_API_KEY), "ollama_url": OLLAMA_URL,
                        "ollama_version": version, "ollama_models": models, "ollama_ready": bool(models),
                        "selected_model": choose_ollama_model(models), "configured_model": selected_ollama_model(),
                        "num_ctx": OLLAMA_NUM_CTX})
            return
        if path == "/api/search":
            term = (parse_qs(parsed.query).get("q") or [""])[0].strip()
            if not term:
                self._json({"results": []})
                return
            pattern = f"%{term}%"
            with DB_LOCK:
                conn = db()
                rows = conn.execute("""SELECT l.id lesson_id,l.title lesson_title,l.video_id,c.id course_id,c.title course_title,ch.title chapter_title
                    FROM lessons l JOIN chapters ch ON l.chapter_id=ch.id JOIN courses c ON ch.course_id=c.id
                    WHERE l.title LIKE ? OR l.notes LIKE ? OR l.transcript_text LIKE ? OR c.title LIKE ?
                    ORDER BY c.updated_at DESC LIMIT 30""", (pattern, pattern, pattern, pattern)).fetchall()
                conn.close()
            self._json({"results": [dict(r) for r in rows]})
            return
        if path.startswith("/api/export"):
            courses = all_courses()
            self._json({"product": "LoomLearn", "version": 1, "exported_at": now_iso(), "courses": courses})
            return
        self._serve_static(path)

    def _serve_static(self, path: str):
        if path in {"/", ""}:
            file_path = STATIC / "index.html"
        else:
            safe = Path(path.lstrip("/"))
            file_path = (STATIC / safe).resolve()
            if STATIC.resolve() not in file_path.parents and file_path != STATIC.resolve():
                self._json({"error": "Not found."}, 404)
                return
        status = 200
        if not file_path.exists() or not file_path.is_file():
            file_path = STATIC / "404.html"
            status = 404
        content_type = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
        if content_type.startswith("text/") or content_type in {"application/javascript", "application/json"}:
            content_type += "; charset=utf-8"
        content = file_path.read_bytes()
        self._headers(status, content_type, {"Content-Length": str(len(content))})
        self.wfile.write(content)

    def do_POST(self):
        path = unquote(urlparse(self.path).path)
        if path.startswith("/api/"):
            expire_youtube_metadata()
        try:
            body = self._body()
            if path == "/api/courses":
                self._create_course(body)
            elif path == "/api/import/transcript":
                self._import_transcript(body)
            elif path == "/api/lessons":
                self._create_lesson(body)
            elif path.endswith("/study-pack") and path.startswith("/api/lessons/"):
                self._generate_pack(path.split("/")[3])
            elif path.endswith("/notes") and path.startswith("/api/lessons/"):
                self._save_notes(path.split("/")[3], body)
            elif path == "/api/import-backup":
                self._import_backup(body)
            elif path == "/api/settings/ollama":
                self._set_ollama_model(body)
            elif path.startswith("/api/lessons/") and path.endswith("/ask"):
                self._ask_lesson(path.split("/")[3], body)
            else:
                self._json({"error": "Endpoint not found."}, 404)
        except ValueError as exc:
            self._json({"error": str(exc)}, 400)
        except RuntimeError as exc:
            self._json({"error": str(exc)}, 502)
        except Exception as exc:
            self._json({"error": f"Something went wrong: {exc}"}, 500)

    def _set_ollama_model(self, body: dict):
        model = str(body.get("model") or "").strip()
        available = ollama_models()
        if model and model not in available:
            raise ValueError("Choose a model that is already installed in Ollama.")
        save_ollama_model(model)
        self._json({"ok": True, "selected_model": model or choose_ollama_model(available), "message": "Local model preference saved."})

    def _ask_lesson(self, lesson_id: str, body: dict):
        question = str(body.get("question") or "").strip()
        if not question:
            raise ValueError("Write a question about this lesson.")
        if len(question) > 2000:
            raise ValueError("Keep the question under 2,000 characters.")
        with DB_LOCK:
            conn = db()
            row = conn.execute("SELECT title,transcript_text,notes FROM lessons WHERE id=?", (lesson_id,)).fetchone()
            conn.close()
        if not row:
            self._json({"error": "Lesson not found."}, 404)
            return
        if not (row["transcript_text"] or "").strip():
            raise ValueError("Add a lesson transcript first. The local tutor answers from your supplied lesson material.")
        history = body.get("history") if isinstance(body.get("history"), list) else []
        answer, model = ollama_lesson_answer(row["title"], row["transcript_text"], row["notes"] or "", question, history)
        self._json({"answer": answer, "model": model, "source": "lesson transcript and notes", "generation_mode": "ollama-local"})

    def _create_course(self, body: dict):
        title = (body.get("title") or "").strip()[:120]
        if not title:
            raise ValueError("Give your course a name.")
        source_lines = body.get("sources") or []
        if isinstance(source_lines, str):
            source_lines = [line.strip() for line in source_lines.splitlines() if line.strip()]
        if not isinstance(source_lines, list):
            raise ValueError("Sources must be a list of YouTube URLs.")
        course_sources = []
        for line in source_lines:
            if str(line).strip():
                course_sources.append(youtube_ids(str(line)))
        if not course_sources and not body.get("create_empty", False):
            raise ValueError("Add at least one YouTube URL, or choose to start with an empty course.")
        grouped: list[tuple[str, list[dict], str, str]] = []
        standalone: list[dict] = []
        seen: set[str] = set()
        for parsed in course_sources:
            if parsed["playlist_id"]:
                name, records = fetch_playlist(parsed["playlist_id"])
                unique = []
                for rec in records:
                    if rec["video_id"] not in seen:
                        unique.append(rec)
                        seen.add(rec["video_id"])
                if unique:
                    grouped.append((name, unique, f"https://www.youtube.com/playlist?list={parsed['playlist_id']}", parsed["playlist_id"]))
            elif parsed["video_id"]:
                if parsed["video_id"] not in seen:
                    rec = fetch_video(parsed["video_id"])
                    standalone.append(rec)
                    seen.add(parsed["video_id"])
        if standalone:
            grouped.insert(0, ("Imported videos", standalone, standalone[0]["url"], ""))
        if course_sources and not grouped:
            raise ValueError("No videos were found in those sources. Check the links and playlist visibility.")
        course_id = new_id()
        stamp = now_iso()
        with DB_LOCK:
            conn = db()
            conn.execute("INSERT INTO courses(id,title,goal,level,description,source_url,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
                         (course_id, title, (body.get("goal") or "").strip()[:500], body.get("level", "Beginner"),
                          (body.get("description") or "").strip()[:2000], " · ".join(str(x) for x in source_lines)[:2000], stamp, stamp))
            if not grouped:
                grouped = [("Start here", [{"video_id": "", "title": "Your first lesson", "url": "", "description": "Add a video or transcript to begin.", "duration_seconds": 0}], "", "")]
            for order, (chapter_name, records, _source, playlist_id) in enumerate(grouped):
                chapter_id = new_id()
                chapter_meta_at = now_iso() if playlist_id and YOUTUBE_API_KEY else ""
                conn.execute("INSERT INTO chapters(id,course_id,title,order_index,playlist_id,metadata_fetched_at) VALUES(?,?,?,?,?,?)", (chapter_id, course_id, chapter_name[:160], order, playlist_id, chapter_meta_at))
                for lesson_order, rec in enumerate(records):
                    conn.execute("""INSERT INTO lessons(id,chapter_id,title,video_id,url,duration_seconds,description,order_index,metadata_fetched_at,source_status,title_source,created_at,updated_at)
                        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""", (new_id(), chapter_id, rec.get("title", "YouTube lesson")[:220], rec.get("video_id", ""),
                        rec.get("url", ""), int(rec.get("duration_seconds") or 0), rec.get("description", "")[:4000], lesson_order, rec.get("metadata_fetched_at", ""), rec.get("source_status", "available"), rec.get("title_source", "user"), stamp, stamp))
            conn.commit()
            result = course_payload(conn, course_id)
            conn.close()
        self._json({"course": result, "message": "Course created."}, 201)

    def _create_lesson(self, body: dict):
        course_id = str(body.get("course_id") or "")
        title = (body.get("title") or "").strip()[:220]
        if not course_id or not title:
            raise ValueError("A course and lesson title are required.")
        video_url = (body.get("url") or "").strip()
        rec = {"video_id": "", "url": "", "title": title, "description": "", "duration_seconds": 0}
        if video_url:
            parsed = youtube_ids(video_url)
            if not parsed["video_id"]:
                raise ValueError("Add a single video URL here, not a playlist URL.")
            rec = fetch_video(parsed["video_id"])
            rec["title"] = title or rec["title"]
            rec["title_source"] = "user"
        chapter_id = str(body.get("chapter_id") or "")
        stamp = now_iso()
        with DB_LOCK:
            conn = db()
            if not conn.execute("SELECT id FROM courses WHERE id=?", (course_id,)).fetchone():
                conn.close()
                raise ValueError("Course not found.")
            if not chapter_id or not conn.execute("SELECT id FROM chapters WHERE id=? AND course_id=?", (chapter_id, course_id)).fetchone():
                chapter_id = new_id()
                conn.execute("INSERT INTO chapters(id,course_id,title,order_index) VALUES(?,?,?,?)", (chapter_id, course_id, (body.get("chapter_title") or "New section")[:160], 999))
            order = conn.execute("SELECT COALESCE(MAX(order_index),-1)+1 n FROM lessons WHERE chapter_id=?", (chapter_id,)).fetchone()["n"]
            lesson_id = new_id()
            conn.execute("""INSERT INTO lessons(id,chapter_id,title,video_id,url,duration_seconds,description,order_index,metadata_fetched_at,source_status,title_source,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""", (lesson_id, chapter_id, title, rec["video_id"], rec["url"], rec["duration_seconds"], rec["description"], order, rec.get("metadata_fetched_at", ""), rec.get("source_status", "available"), "user", stamp, stamp))
            conn.execute("UPDATE courses SET updated_at=? WHERE id=?", (stamp, course_id))
            conn.commit()
            result = course_payload(conn, course_id)
            conn.close()
        self._json({"course": result, "lesson_id": lesson_id}, 201)

    def _import_transcript(self, body: dict):
        lesson_id = str(body.get("lesson_id") or "")
        raw = body.get("text") or ""
        if not lesson_id:
            raise ValueError("Select a lesson first.")
        normalized, segments = parse_transcript(raw)
        source = (body.get("source") or "pasted/uploaded transcript")[:100]
        stamp = now_iso()
        with DB_LOCK:
            conn = db()
            cur = conn.execute("UPDATE lessons SET transcript_text=?,transcript_segments=?,transcript_source=?,study_pack='{}',updated_at=? WHERE id=?",
                               (normalized, json.dumps(segments, ensure_ascii=False), source, stamp, lesson_id))
            if not cur.rowcount:
                conn.close()
                raise ValueError("Lesson not found.")
            conn.execute("UPDATE courses SET updated_at=? WHERE id=(SELECT ch.course_id FROM chapters ch JOIN lessons l ON l.chapter_id=ch.id WHERE l.id=?)", (stamp, lesson_id))
            conn.commit()
            conn.close()
        self._json({"ok": True, "segment_count": len(segments), "transcript": normalized, "segments": segments})

    def _generate_pack(self, lesson_id: str):
        with DB_LOCK:
            conn = db()
            row = conn.execute("SELECT transcript_text FROM lessons WHERE id=?", (lesson_id,)).fetchone()
            conn.close()
        if not row:
            raise ValueError("Lesson not found.")
        if not (row["transcript_text"] or "").strip():
            raise ValueError("Add a transcript before generating a study pack.")
        pack = ollama_study_pack(row["transcript_text"]) or offline_study_pack(row["transcript_text"])
        stamp = now_iso()
        with DB_LOCK:
            conn = db()
            conn.execute("UPDATE lessons SET study_pack=?,updated_at=? WHERE id=?", (json.dumps(pack, ensure_ascii=False), stamp, lesson_id))
            conn.execute("UPDATE courses SET updated_at=? WHERE id=(SELECT ch.course_id FROM chapters ch JOIN lessons l ON l.chapter_id=ch.id WHERE l.id=?)", (stamp, lesson_id))
            conn.commit()
            conn.close()
        self._json({"study_pack": pack})

    def _save_notes(self, lesson_id: str, body: dict):
        notes = (body.get("notes") or "")[:30000]
        stamp = now_iso()
        with DB_LOCK:
            conn = db()
            cur = conn.execute("UPDATE lessons SET notes=?,updated_at=? WHERE id=?", (notes, stamp, lesson_id))
            if not cur.rowcount:
                conn.close()
                raise ValueError("Lesson not found.")
            conn.execute("UPDATE courses SET updated_at=? WHERE id=(SELECT ch.course_id FROM chapters ch JOIN lessons l ON l.chapter_id=ch.id WHERE l.id=?)", (stamp, lesson_id))
            conn.commit()
            conn.close()
        self._json({"ok": True, "saved_at": stamp})

    def _import_backup(self, body: dict):
        if body.get("product") != "LoomLearn" or not isinstance(body.get("courses"), list):
            raise ValueError("That file is not a Vought backup.")
        created = 0
        stamp = now_iso()
        with DB_LOCK:
            conn = db()
            for source_course in body["courses"]:
                course_id = new_id()
                conn.execute("INSERT INTO courses(id,title,goal,level,description,source_url,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
                    (course_id, source_course.get("title", "Imported course")[:120], source_course.get("goal", ""), source_course.get("level", "Beginner"), source_course.get("description", ""), source_course.get("source_url", ""), stamp, stamp))
                for ci, source_chapter in enumerate(source_course.get("chapters", [])):
                    chapter_id = new_id()
                    conn.execute("INSERT INTO chapters(id,course_id,title,order_index,playlist_id,metadata_fetched_at) VALUES(?,?,?,?,?,?)", (chapter_id, course_id, source_chapter.get("title", "Imported section")[:160], ci, source_chapter.get("playlist_id", ""), source_chapter.get("metadata_fetched_at", "")))
                    for li, lesson in enumerate(source_chapter.get("lessons", [])):
                        conn.execute("""INSERT INTO lessons(id,chapter_id,title,video_id,url,duration_seconds,description,transcript_text,transcript_segments,transcript_source,notes,completed,progress_seconds,study_pack,order_index,metadata_fetched_at,source_status,title_source,created_at,updated_at)
                            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (new_id(), chapter_id, lesson.get("title", "Imported lesson")[:220], lesson.get("video_id", ""), lesson.get("url", ""), int(lesson.get("duration_seconds") or 0), lesson.get("description", ""), lesson.get("transcript_text", ""), json.dumps(lesson.get("transcript_segments", []), ensure_ascii=False), lesson.get("transcript_source", ""), lesson.get("notes", ""), int(bool(lesson.get("completed"))), int(lesson.get("progress_seconds") or 0), json.dumps(lesson.get("study_pack", {}), ensure_ascii=False), li, lesson.get("metadata_fetched_at", ""), lesson.get("source_status", "available"), lesson.get("title_source", "user"), stamp, stamp))
                created += 1
            conn.commit()
            conn.close()
        expire_youtube_metadata(force=True)
        self._json({"ok": True, "courses_imported": created}, 201)

    def do_PATCH(self):
        path = unquote(urlparse(self.path).path)
        if path.startswith("/api/"):
            expire_youtube_metadata()
        try:
            body = self._body()
            stamp = now_iso()
            if path.startswith("/api/lessons/"):
                lesson_id = path.rsplit("/", 1)[-1]
                allowed = {k: body[k] for k in ("completed", "progress_seconds", "title") if k in body}
                if not allowed:
                    raise ValueError("No supported lesson fields were supplied.")
                updates, values = [], []
                for key, value in allowed.items():
                    if key == "completed":
                        value = 1 if value else 0
                    elif key == "progress_seconds":
                        value = max(0, int(value))
                    else:
                        value = str(value).strip()[:220]
                    updates.append(f"{key}=?")
                    values.append(value)
                updates.append("updated_at=?")
                values.extend([stamp, lesson_id])
                with DB_LOCK:
                    conn = db()
                    cur = conn.execute(f"UPDATE lessons SET {','.join(updates)} WHERE id=?", values)
                    if not cur.rowcount:
                        conn.close()
                        self._json({"error": "Lesson not found."}, 404)
                        return
                    conn.execute("UPDATE courses SET updated_at=? WHERE id=(SELECT ch.course_id FROM chapters ch JOIN lessons l ON l.chapter_id=ch.id WHERE l.id=?)", (stamp, lesson_id))
                    course_id = conn.execute("SELECT ch.course_id FROM chapters ch JOIN lessons l ON l.chapter_id=ch.id WHERE l.id=?", (lesson_id,)).fetchone()[0]
                    result = course_payload(conn, course_id)
                    conn.commit()
                    conn.close()
                self._json({"course": result})
            elif path.startswith("/api/courses/"):
                course_id = path.rsplit("/", 1)[-1]
                title = (body.get("title") or "").strip()[:120]
                if not title:
                    raise ValueError("Course name cannot be empty.")
                with DB_LOCK:
                    conn = db()
                    cur = conn.execute("UPDATE courses SET title=?,updated_at=? WHERE id=?", (title, stamp, course_id))
                    if not cur.rowcount:
                        conn.close()
                        self._json({"error": "Course not found."}, 404)
                        return
                    result = course_payload(conn, course_id)
                    conn.commit()
                    conn.close()
                self._json({"course": result})
            else:
                self._json({"error": "Endpoint not found."}, 404)
        except ValueError as exc:
            self._json({"error": str(exc)}, 400)

    def do_DELETE(self):
        path = unquote(urlparse(self.path).path)
        if path.startswith("/api/"):
            expire_youtube_metadata()
        if path.startswith("/api/courses/"):
            course_id = path.rsplit("/", 1)[-1]
            with DB_LOCK:
                conn = db()
                cur = conn.execute("DELETE FROM courses WHERE id=?", (course_id,))
                conn.commit()
                conn.close()
            if cur.rowcount:
                self._json({"ok": True})
            else:
                self._json({"error": "Course not found."}, 404)
        else:
            self._json({"error": "Endpoint not found."}, 404)


def main():
    load_dotenv()
    init_db()
    expire_youtube_metadata(force=True)
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print("\n  VOUGHT  ·  Your videos, turned into a learning path")
    print(f"  Local workspace: http://{HOST}:{PORT}")
    models = ollama_models()
    selected = choose_ollama_model(models)
    print(f"  YouTube API: {'configured' if YOUTUBE_API_KEY else 'not configured (single videos / multiple URLs still work)'}")
    print(f"  Local AI: {selected if selected else 'Ollama not detected (extractive fallback available)'}")
    print("  No cloud account or hosted AI API is used by this edition.")
    print("  Data stays in ./data/loomlearn.sqlite3  ·  Press Ctrl+C to stop\n")
    if os.environ.get("OPEN_BROWSER", "1").strip().lower() not in {"0", "false", "no"}:
        threading.Timer(0.8, lambda: webbrowser.open(f"http://{HOST}:{PORT}")).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping Vought...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
