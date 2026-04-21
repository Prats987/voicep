# VoicePay — Backend

Multilingual voice-payment API built with FastAPI.

---

## Overview

The backend handles all voice biometric processing, payment session management, and multilingual speech I/O. It exposes a REST API consumed by the VoicePay frontend and is designed with a strict privacy-first architecture — no raw audio is ever persisted beyond the moment of embedding extraction.

---

## Features

- **Voice Biometrics** — 256-dim ECAPA-TDNN embeddings encrypted with AES-256-GCM.
- **Multilingual Support** — 9+ Indian languages via Whisper (speech-to-text) and gTTS (text-to-speech).
- **Anti-Spoofing** — LCNN-based spoof detection and liveness verification on every auth attempt.
- **Privacy First** — Encrypted-at-rest voiceprints, in-memory-only decryption, and versioned consent management.
- **Noise Suppression** — RNNoise preprocessing for robust recognition in real-world environments.
- **Dialect & Tone Analysis** — Contextual dialect detection and tone analysis during command processing.
- **Biometric Audit Logging** — Append-only log of every voice authentication attempt.

---

## Project Structure

```
backend/
├── main.py                         # FastAPI entrypoint
├── config.py                       # Environment and app config
├── requirements.txt
├── .env.example
├── routers/
│   ├── enroll.py                   # Voice enrollment routes
│   └── payment.py                  # Payment flow routes
├── models/
│   └── schemas.py                  # Pydantic request/response schemas
├── services/
│   ├── anti_spoofing.py            # LCNN-based spoof detection
│   ├── liveness_check.py           # Liveness verification
│   ├── nlp_parser.py               # Payment intent parsing
│   ├── speech_command.py           # Voice command processing
│   ├── payment_handler.py          # Core payment logic
│   ├── tts_engine.py               # Text-to-speech (gTTS)
│   ├── language_select.py          # Language detection and switching
│   ├── audio_utils.py              # Audio preprocessing utilities
│   ├── session_store.py            # In-memory payment session state
│   ├── transaction_logger.py       # Transaction persistence
│   ├── privacy_manager.py          # Consent and secure deletion
│   ├── audit_logger.py             # Biometric audit log writer
│   ├── stubs.py                    # Fallback stubs for unintegrated modules
│   └── app.py                      # Legacy CLI flow (not part of FastAPI server)
├── tests/
│   └── test_endpoints.py
├── data/
│   ├── contacts.json               # Registered contact directory
│   ├── transactions.json           # Persisted transaction records
│   ├── consent_logs.json           # Created on first consent event
│   └── biometric_audit_logs.jsonl  # Append-only biometric audit stream
├── enrolled_voices/                # Encrypted voiceprint store (.enc files)
├── temp_audio/                     # Transient audio (auto-cleared)
└── logs/
```

---

## Setup

### 1. Create and activate a virtual environment

```bash
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure environment

```bash
cp .env.example .env
```

Edit `.env` and set the required values. At minimum, configure your AES encryption key source and any external service credentials.

---

## Running the Server

```bash
uvicorn main:app --reload --port 8000
```

API documentation:
- Swagger UI → `http://localhost:8000/docs`
- ReDoc → `http://localhost:8000/redoc`

---

## Running Tests

```bash
pytest tests/ -v
```

Optional curl smoke tests (requires a running server):

```bash
bash test_curl.sh
```

---

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/v1/enroll` | Register or update a user's voice |
| `POST` | `/api/v1/pay/start` | Validate voice command, create payment session |
| `POST` | `/api/v1/pay/confirm` | Confirm challenge phrase, execute payment |
| `GET` | `/api/v1/pay/phrase/{lang}` | Fetch language-specific challenge phrase |
| `GET` | `/api/v1/transactions/{user_id}` | Retrieve transaction history |

### Enrollment request parameters

| Parameter | Type | Description |
|---|---|---|
| `consent_given` | `bool` | Must be `true` to proceed with enrollment |
| `consent_version` | `string` | Policy version string (e.g. `"v1.2"`) |

---

## Voiceprint Security Flow

```
1. Receive enrollment audio as temporary WAV
2. Extract 256-dim ECAPA-TDNN embedding
3. Encrypt embedding using AES-256-GCM
4. Store encrypted payload as .enc file
5. Delete raw WAV immediately
6. On verification: decrypt in memory → compare → clear sensitive buffers
```

The AES-256-GCM key is sourced from environment configuration — never hardcoded or stored alongside the encrypted data.

---

## Privacy & Consent

- Consent must be collected before enrollment is permitted.
- Consent expires after **90 days** (UTC) and must be renewed.
- Consent events are stored in `data/consent_logs.json` with `user_id`, `timestamp`, `consent_version`, `scope`, and `consent_given`.
- Voice auth attempts are stored append-only in `data/biometric_audit_logs.jsonl` with `session_id`, `timestamp`, `similarity_score`, and `result`.

---

## Secure Data Deletion

Use `delete_all_data()` to safely wipe all sensitive local artifacts:

```python
from services.privacy_manager import delete_all_data

delete_all_data()
```

What gets deleted:

| Artifact | Location |
|---|---|
| Encrypted voiceprints | `enrolled_voices/*.enc` |
| Temporary audio | `temp_audio/*`, `services/audio/*` |
| Consent logs | `data/consent_logs.json` |
| Biometric audit logs | `data/biometric_audit_logs.jsonl` |

The function is safe to call when files or directories are missing — it will not raise errors and prints a clear summary of what was deleted.

---

## Development Notes

- `services/stubs.py` provides fallback behaviour for modules not yet integrated. Remove stubs as real implementations land.
- `services/app.py` is a legacy CLI entrypoint kept for local testing. It is separate from the FastAPI server and not imported by `main.py`.
- `services/audit_logger.log_biometric_attempt(...)` is designed to be reusable by a future `services/spoof_detector.py` module.
- When adding new service modules, use `services.*` imports for consistency across the codebase.
- Runtime-generated files (`data/consent_logs.json`, `data/biometric_audit_logs.jsonl`, `enrolled_voices/`, `temp_audio/`, `logs/`) are excluded from version control via `.gitignore`.