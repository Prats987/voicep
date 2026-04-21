# VoicePay — Frontend

Modern, accessible React interface for voice-authenticated payments.

</div>

---

## Overview

The VoicePay frontend guides users through voice enrollment, payment initiation, and transaction confirmation with a fluid, multilingual UI. It communicates with the VoicePay FastAPI backend for all biometric and payment operations.

---

## Features

- **Voice Enrollment & Verification** — Step-by-step guided onboarding for voice biometrics with real-time feedback.
- **Multilingual UI** — Seamless language switching across 9+ Indian languages to match backend support.
- **Secure Payment Flow** — Voice-authenticated transaction initiation and challenge-phrase confirmation.
- **Receipt Management** — Download and share payment receipts as PDFs, powered by `jsPDF` and `html2canvas`.
- **Blockchain Explorer** — Integrated transaction transparency view.
- **Responsive Design** — Fluid layout across desktop and mobile with smooth Framer Motion animations.

---

## Tech Stack

| Layer | Technology |
|---|---|
| Framework | React 19 + Vite |
| Styling | Tailwind CSS 4 |
| Animations | Framer Motion |
| Icons | Lucide React |
| PDF Generation | jsPDF + html2canvas |

---

## Getting Started

### Prerequisites

- Node.js v18+

### 1. Install dependencies

```bash
npm install
```

### 2. Configure environment

Create a `.env.local` file in the frontend root:

```env
VITE_API_BASE_URL=http://localhost:8000    # VoicePay backend URL
GEMINI_API_KEY=your_key_here              # Only needed for AI-powered features
```

### 3. Start the development server

```bash
npm run dev
```

The app will be available at `http://localhost:3000`.

---

## Available Scripts

| Script | Description |
|---|---|
| `npm run dev` | Start development server with hot reload |
| `npm run build` | Build for production (output in `dist/`) |
| `npm run preview` | Preview the production build locally |
| `npm run lint` | Run ESLint across the project |

---

## Project Structure

```
frontend/
├── public/                 # Static assets
├── src/
│   ├── components/         # Reusable UI components
│   ├── pages/              # Route-level page components
│   ├── hooks/              # Custom React hooks
│   ├── services/           # API client and backend integration
│   ├── utils/              # Helper utilities
│   └── main.jsx            # Application entry point
├── .env.local              # Local environment variables (not committed)
├── package.json
├── vite.config.js
└── tailwind.config.js
```

---

## Connecting to the Backend

The frontend expects the VoicePay backend to be running at the URL specified in `VITE_API_BASE_URL`. See the [backend README](../backend/README.md) for setup instructions. With default settings, the backend runs at `http://localhost:8000`.

---

## Environment Variables

| Variable | Required | Description |
|---|---|---|
| `VITE_API_BASE_URL` | Yes | Base URL of the VoicePay FastAPI backend |
| `GEMINI_API_KEY` | Optional | Google Gemini API key for AI-enhanced features |

> `.env.local` is excluded from version control. Never commit API keys.