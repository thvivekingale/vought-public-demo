# Vought — End-to-End User Flows

This document describes the current user journeys for both editions. The two editions share the same learning mental model, but they intentionally differ in identity, storage, AI execution and deployment.

## 1. At a glance

| Journey | Open Source (local) | LIVE (public web app) |
|---|---|---|
| Entry | Start the local server, open `127.0.0.1:8765` | Visit the public site URL |
| Identity | No account; one local workspace | Email/password or Google OAuth (when configured) |
| Data owner | The computer running Vought | The signed-in account |
| Database | Local SQLite | Cloudflare D1 |
| AI | Ollama on the same computer; extractive fallback for study kits | Server-configured Gemini, Groq or Workers AI study-kit path |
| Lesson tutor | Available with Ollama; grounded in lesson transcript and notes | A dedicated chat tutor is not part of the current LIVE lesson UI |
| Speech-to-text | Optional local faster-whisper command-line tool | Not included as an integrated LIVE workflow |
| Backup | JSON export and restore | JSON export and restore |
| Sharing / sync | No accounts, sharing or automatic cloud sync | Private per-account library; community-course marketplace is future work |

Both editions use the official YouTube embedded player. Playback requires internet. Individual video URLs can be added without a YouTube Data API key; public playlist expansion and richer metadata require an optional official API key.

---

## 2. Open Source — local first-run and learning journey

### First launch

```mermaid
flowchart TD
  A[Download and extract Open Source ZIP] --> B[Install Python 3.10+]
  B --> C{Want AI features?}
  C -->|Yes| D[Install Ollama]
  D --> E[Download a local model, e.g. qwen3:4b]
  E --> F[Run run_windows.bat or run_macos_linux.sh]
  C -->|Not now| F
  F --> G[Open http://127.0.0.1:8765]
  G --> H[Personal workspace dashboard]
  H --> I[Settings: detect Ollama and select installed model]
  I --> J[Create first course]
```

Ollama is optional. Without it, the course library, transcript import, notes, progress, backups and extractive study-kit fallback still work. The dedicated lesson tutor requires Ollama. The first Ollama model download requires internet; subsequent inference runs locally.

### Student learning journey

```mermaid
flowchart TD
  A[Overview dashboard] --> B[Create a course]
  B --> C{Choose source}
  C -->|One video / several URLs| D[Paste YouTube video URLs]
  C -->|Playlist| E[Paste playlist URL]
  C -->|No source yet| F[Start an empty course]
  D --> G[Name course, set level and goal]
  E --> H{YouTube Data API key configured?}
  H -->|Yes| I[Expand public playlist metadata]
  H -->|No| J[Show import limitation; add individual video URLs or configure key]
  I --> G
  J --> G
  F --> G
  G --> K[Course outline: chapters and lessons]
  K --> L[Open a lesson]
  L --> M[Learn: official YouTube embed]
  M --> N[Transcript tab: paste or upload VTT / SRT / TXT]
  N --> O[Timestamped transcript segments]
  O --> P[My notes: write and save lesson notes]
  P --> Q{Generate study kit}
  Q -->|Ollama available| R[Local model creates summary, key terms, flashcards and MCQs]
  Q -->|Ollama unavailable| S[Clearly labelled extractive fallback for study kit]
  R --> T[Review study kit]
  S --> T
  T --> U[Revision Studio: active-recall flashcards]
  U --> V[Mark lesson complete / record progress manually]
  V --> W[Continue next lesson or search library]
  W --> X[Export JSON backup]
```

### Main workspace navigation

1. **Overview** — course statistics, continue-learning entry point and an empty state before the first course.
2. **My learning** — all courses; open a course to see its chapter/lesson outline.
3. **Course workspace** — choose a lesson, then use Learn, Transcript, My notes, Study kit and Ask local AI tabs.
4. **My notes** — browse notes collected across lessons and jump back to their source lesson.
5. **Revision studio** — review generated flashcards across courses using active recall. This is not yet an FSRS/SM-2 scheduled repetition system.
6. **Settings & integrations** — check Ollama, refresh installed models, select the active model, optionally configure YouTube metadata, and export/restore backups.

### Local lesson details

- **Learn:** open the official YouTube player; add lessons and use manual progress controls. Vought does not automatically read the YouTube player's watch position.
- **Transcript:** paste text or upload `.vtt`, `.srt` or `.txt`; timestamped formats create navigable segments.
- **My notes:** write notes and save them against the lesson; the notes library aggregates them.
- **Study kit:** generate summary, terminology, flashcards and quiz questions from the transcript. Ollama generation is local; otherwise the study-kit fallback is explicitly labelled.
- **Ask local AI:** ask questions grounded in the current lesson transcript and notes. The tutor requires an installed/running Ollama model and does not promise answers beyond the supplied source.

### Optional local media transcription

If the user has a media file already stored on their computer and is permitted to process it, install `requirements-transcription.txt` and run `tools/transcribe_local_media.py`. Import the resulting VTT/SRT into a lesson. This tool does not download YouTube videos or fetch YouTube captions.

### Local recovery and data safety

- If Ollama is unavailable: normal course work remains available; study-kit generation falls back; Ask local AI reports that the model is unavailable.
- If a video cannot be embedded: the user can open the source on YouTube; lesson notes/transcripts remain in the local course.
- If the server is stopped: restart the launcher; data remains in `data/loomlearn.sqlite3`.
- Before moving/updating the app: use **Settings → Export full backup**. The `data/` directory is runtime user data and is not included in the source archive.
- Do not expose the local server directly to the public internet. It is a single-user local app, not a multi-user production server.

---

## 3. LIVE — public website and account journey

### Visitor to signed-in workspace

```mermaid
flowchart TD
  A[Visit public Vought URL] --> B[Public landing page]
  B --> C{Choose an entry path}
  C -->|Create account with email| D[Registration form: name, email, password, terms consent]
  D --> E[Email verification message]
  E --> F[Open verification link]
  F --> G[Return to sign-in]
  C -->|Continue with Google| H[Google OAuth consent]
  H --> I[Verified Google identity callback]
  I --> J[Create or match account and issue session]
  G --> K[Sign in with verified email and password]
  K --> J
  J --> L[Authenticated workspace at /]
  L --> M[User's private course dashboard]
```

Configuration requirements:
- Email registration and password reset require the operator to configure a working Resend sender (`RESEND_API_KEY` and `MAIL_FROM`). If email delivery is not configured, email registration is unavailable.
- Google sign-in requires Google OAuth client credentials and the exact callback URL. The UI hides Google login if the operator has not configured it.
- Email/password login is blocked until the email address is verified.
- Sessions use secure, HttpOnly cookies; protected app routes and APIs require a valid session.

### LIVE student learning journey

```mermaid
flowchart TD
  A[Authenticated dashboard] --> B[Create a course]
  B --> C[Enter course title, level, goal and sources]
  C --> D{Source type}
  D -->|Video URL(s)| E[Resolve available video metadata]
  D -->|Playlist URL| F[YouTube Data API playlist expansion, if configured]
  D -->|Empty course| G[Create course without lessons]
  E --> H[Course outline]
  F --> H
  G --> H
  H --> I[Open lesson]
  I --> J[Learn: YouTube iframe]
  J --> K[Transcript: paste/upload permitted VTT, SRT or text]
  K --> L[Save lesson notes]
  L --> M[Generate Study Kit]
  M --> N[Configured cloud AI provider, or labelled fallback]
  N --> O[Review summary, terms, flashcards and quiz]
  O --> P[Revision Studio: active recall]
  P --> Q[Mark lesson complete / record progress manually]
  Q --> R[Continue course, search, or open notes]
  R --> S[Export personal JSON backup]
```

### LIVE main navigation

1. **Public landing page** — product explanation, product-preview visual, primary sign-up CTA, privacy, terms and support links.
2. **Sign in / Create account** — email/password or Google sign-in, subject to operator configuration.
3. **Overview** — signed-in user's course statistics and continue-learning route.
4. **My learning** — user-owned courses and their lesson outline.
5. **Course workspace** — Learn, Transcript, My notes and Study kit tabs.
6. **My notes** — notes belonging only to the signed-in user.
7. **Revision studio** — flashcards collected from generated study kits.
8. **Settings** — account details, available server-side AI providers, YouTube integration state, backup/restore and account deletion.
9. **Support** — support request form; an operator must configure and monitor the support queue.

### LIVE data and AI boundaries

- Course, chapter, lesson, transcript, notes, progress and study-kit data are stored in D1 and associated with the authenticated user.
- All private course endpoints are protected by the session check and ownership checks.
- Gemini, Groq and optional Workers AI are server-side study-kit generation paths. API keys must be stored as Worker secrets, never in browser code.
- In this build, AI provider availability is configured by the operator. The user can see provider availability, but cannot enter personal API keys in the workspace.
- A dedicated conversational lesson tutor is not currently exposed in the LIVE UI; the local edition has the lesson-specific Ollama tutor.
- R2 is reserved in the deployment configuration. Current transcript text is stored in D1; a full user-facing R2 attachment workflow is not yet shipped.

### LIVE recovery and account lifecycle

- Wrong password / unknown account: show sign-in error; user can request password reset if email sending is configured.
- Unverified email: sign-in is blocked; user can request a verification email again.
- Expired verification or reset link: return to sign-in and request a new link.
- Cloud AI unavailable: study-kit generation returns a provider error or uses the built-in extractive fallback when no provider yields a pack. The user can retry after the operator restores configuration/quota.
- YouTube playlist API unavailable: import individual video URLs or retry after the operator configures the official API key.
- Account deletion: user confirms the account email; account and associated D1 data are deleted. Export a backup first.
- Support requests: intake is stored in D1; the operator must configure an admin email and regularly review the queue.

---

## 4. Same learning mental model, different operating model

```mermaid
flowchart LR
  S[Source: YouTube video / playlist] --> C[Course]
  C --> CH[Chapter]
  CH --> L[Lesson]
  L --> T[Transcript]
  L --> N[Personal notes]
  T --> AI[Study-kit generation]
  N --> AI
  AI --> SK[Summary / terms / flashcards / quiz]
  SK --> R[Revision Studio]
  L --> P[Completion and manual progress]
  R --> P
```

This course-to-lesson-to-revision model is shared by both editions. The execution changes:

| Concern | Open Source | LIVE |
|---|---|---|
| Identity boundary | One local workspace | Account/session boundary |
| AI privacy | Transcript and notes go to local Ollama | Transcript is sent to the operator-configured cloud provider when AI is used |
| Storage boundary | Local disk and SQLite | Cloudflare D1 (R2 integration is future work) |
| Availability | Depends on your device being on | Depends on Cloudflare and configured providers |
| Learning tutor | Local Ollama chat | Not in current LIVE UI |

## 5. Moving between editions

Both editions support JSON backup export and restore. There is **no automatic synchronization** between them. To move a course collection:

1. Export a JSON backup from the source edition.
2. Keep an untouched copy of the original backup.
3. Import it into the destination edition using **Settings → Restore backup**.
4. Open several courses and inspect lessons, transcript text, notes, study kits and progress.

The local and LIVE API export envelopes are not identical in version metadata (local currently exports version 1; LIVE exports version 2), though both use the `product: Vought` and `courses` structure. Treat cross-edition restore as a manual migration and validate a backup copy before relying on it for your only copy of important data.

## 6. Important product truth: progress and retention

- Watch progress is manually recorded in both editions; it is not automatically synchronized with YouTube's playback position.
- Marking a lesson complete is a user action.
- Revision Studio is active-recall flashcard practice. It is not yet an adaptive FSRS/SM-2 spaced-repetition scheduler.
- Study-kit quality depends on transcript quality and available model/provider. Users should check generated explanations and quiz answers against their source material.
- No transcript is assumed to exist for every YouTube video. Import captions the user can access and is permitted to process.

## 7. Suggested first-use checklist

### Open Source
- [ ] Start the local server and open the workspace.
- [ ] Create a test course with one video URL.
- [ ] Open the embedded lesson.
- [ ] Import a small VTT/SRT transcript.
- [ ] Save lesson notes.
- [ ] Select an installed Ollama model and generate a study kit.
- [ ] Ask one question in Ask local AI.
- [ ] Mark a lesson complete and export a JSON backup.

### LIVE (after operator deployment)
- [ ] Open the public landing page while signed out.
- [ ] Register with email and verify the message.
- [ ] Sign in; test Google OAuth separately if configured.
- [ ] Create a test course and import a video.
- [ ] Import a transcript, save notes and generate a study kit.
- [ ] Verify another test account cannot read the first account's courses.
- [ ] Export and restore a backup.
- [ ] Test password reset, sign-out, account deletion and support intake.

