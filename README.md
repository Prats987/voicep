# VoicePay

**Voice-authenticated payments for everyone — in any Indian language.**

[![FastAPI](https://img.shields.io/badge/FastAPI-0.100+-009688?style=flat&logo=fastapi)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-19-61DAFB?style=flat&logo=react)](https://react.dev/)
[![Python](https://img.shields.io/badge/Python-3.10+-3776AB?style=flat&logo=python)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-MIT-blue?style=flat)](LICENSE)

</div>

---

## What is VoicePay?

VoicePay is a full-stack, voice-controlled payment platform designed for accessibility and security. Users enroll their voice once, then authenticate payments hands-free — in their preferred Indian language. The system uses state-of-the-art biometric models, AES-256-GCM encryption, and anti-spoofing layers to ensure that every transaction is both convenient and secure.

---

## Key Features

| Feature | Description |
|---|---|
| **Voice Biometrics** | ECAPA-TDNN voice embeddings encrypted with AES-256-GCM |
| **Multilingual** | 9+ Indian languages via Whisper (STT) and gTTS (TTS) |
| **Anti-Spoofing** | LCNN-based spoof detection + liveness verification |
| **Privacy First** | Encrypted-at-rest storage, in-memory decryption, consent management |
| **Receipt Management** | Downloadable and shareable PDF receipts |
| **Blockchain Explorer** | Transaction transparency via integrated explorer |
| **Responsive UI** | Fluid experience across desktop and mobile |

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────────┐
│                    VoicePay System                       │
│                                                         │
│  ┌──────────────┐          ┌──────────────────────────┐ │
│  │   Frontend   │  REST    │        Backend           │ │
│  │  React + Vite│ ───────► │  FastAPI (Python)        │ │
│  │  Tailwind CSS│          │                          │ │
│  │  Framer Motion│         │  ┌──────────────────┐   │ │
│  └──────────────┘          │  │  Voice Pipeline  │   │ │
│                            │  │  Whisper → ECAPA │   │ │
│                            │  │  LCNN Anti-Spoof │   │ │
│                            │  └──────────────────┘   │ │
│                            │                          │ │
│                            │  ┌──────────────────┐   │ │
│                            │  │  Secure Storage  │   │ │
│                            │  │  AES-256-GCM     │   │ │
│                            │  │  .enc voiceprints│   │ │
│                            │  └──────────────────┘   │ │
│                            └──────────────────────────┘ │
└─────────────────────────────────────────────────────────┘
```

---

## Repository Structure

```
VoicePay/
├── frontend/               # React + Vite application
│   ├── src/
│   ├── public/
│   ├── package.json
│   └── README.md
│
└── backend/                # FastAPI application
    ├── main.py
    ├── config.py
    ├── requirements.txt
    ├── routers/            # API route handlers
    ├── models/             # Request/response schemas
    ├── services/           # Domain logic and integrations
    ├── tests/
    ├── data/
    └── README.md
```

---

## Getting Started

### Prerequisites

- Python 3.10+
- Node.js v18+

### 1. Clone the repository

```bash
git clone https://github.com/your-username/voicepay.git
cd voicepay
```

### 2. Start the Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env           # Edit .env with your values
uvicorn main:app --reload --port 8000
```

Backend API docs available at:
- Swagger UI → `http://localhost:8000/docs`
- ReDoc → `http://localhost:8000/redoc`

### 3. Start the Frontend

```bash
cd frontend
npm install
# Add GEMINI_API_KEY to .env.local if using AI features
npm run dev
```

Frontend available at `http://localhost:3000`.

---

## API Reference

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/v1/enroll` | Register or update a user's voice |
| `POST` | `/api/v1/pay/start` | Validate voice command, create payment session |
| `POST` | `/api/v1/pay/confirm` | Confirm challenge phrase, execute payment |
| `GET` | `/api/v1/pay/phrase/{lang}` | Fetch language-specific challenge phrase |
| `GET` | `/api/v1/transactions/{user_id}` | Retrieve transaction history |

---

## Security & Privacy

VoicePay is designed with a privacy-first architecture:

- **Consent gating** — enrollment is blocked without explicit, versioned user consent.
- **Consent expiry** — consent expires after 90 days and must be re-collected.
- **Encrypted-at-rest** — voice embeddings are stored only as AES-256-GCM `.enc` files; raw WAVs are deleted immediately after embedding extraction.
- **In-memory decryption** — embeddings are decrypted in memory for comparison and then cleared.
- **Biometric audit log** — all voice authentication attempts are recorded in an append-only log.
- **Secure deletion** — `delete_all_data()` safely wipes all sensitive local artifacts.

---

## Tech Stack

**Frontend** — React 19, Vite, Tailwind CSS 4, Framer Motion, Lucide React, jsPDF, html2canvas

**Backend** — FastAPI, Python 3.10+, Whisper, ECAPA-TDNN, LCNN, gTTS, RNNoise

---
© 2026 . All rights reserved. Private and confidential.

