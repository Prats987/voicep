# VoicePay Architecture

## Project Overview

VoicePay is a FastAPI-based voice payment backend that authenticates a user through a layered audio pipeline before preparing a payment transaction. The system is organized as a set of small, swappable modules so that audio capture, cleaning, spoof detection, speaker verification, transcription, NLP parsing, and payment execution can evolve independently.

The current implementation emphasizes three goals:

- Strong biometric security through layered checks
- Minimal sensitive-data retention through temporary audio handling and encrypted embeddings
- A modular architecture that can be extended toward production payment rails and multilingual voice workflows

The backend currently supports API-driven enrollment and payment flows, with a legacy CLI flow kept for local demonstration and validation.

## System Flow

```mermaid
flowchart TD
    A[Voice Input] --> B[VAD
Speech-only capture]
    B --> C[SNR Validation]

    C -->|SNR below threshold| C1[Reject request
Low-quality audio]
    C -->|SNR acceptable| D[RNNoise
Noise reduction]

    D --> E[Anti-spoof Gate]
    E --> F{Spoof detected?}
    F -->|Yes| F1[Reject request
Block authentication]
    F -->|No| G[Speaker Verification]

    G --> H{Voice match passes?}
    H -->|No| H1[Reject request
Identity mismatch]
    H -->|Yes| I[STT
Speech-to-Text]

    I --> J[NLP
Intent + entity extraction]
    J --> K[Payment
Current: mock executor]

    subgraph Security_Layering[Security layering]
      E
      F
      G
      H
    end

    subgraph Privacy_Layering[Privacy handling]
      B
      C
      D
      I
      J
    end
```

## Pipeline Stages

| Stage | What it does | Implemented in | Library / model |
|---|---|---|---|
| Voice Input | Captures microphone audio from the client or CLI demo. | [services/record_audio.py](services/record_audio.py), [routers/payment.py](routers/payment.py), [services/app.py](services/app.py) | `sounddevice`, `scipy.io.wavfile` |
| VAD | Removes silence and keeps only voiced frames before downstream processing. | [services/record_audio.py](services/record_audio.py) | `webrtcvad` |
| SNR Validation | Rejects low-quality captures when measured signal-to-noise ratio falls below the configured threshold. | [services/record_audio.py](services/record_audio.py), [services/audio_utils.py](services/audio_utils.py) | `librosa`, `numpy` |
| RNNoise | Reduces background noise before transcription and verification. | [services/noise_processor.py](services/noise_processor.py), [services/speech_command.py](services/speech_command.py), [routers/payment.py](routers/payment.py), [services/verify_speaker.py](services/verify_speaker.py) | `rnnoise-python`, `librosa`, `soundfile` |
| Anti-spoof Gate | Applies a fast liveness pre-filter and then a pretrained spoof detector. Blocks synthetic or replayed audio before identity checks. | [services/anti_spoofing.py](services/anti_spoofing.py), [services/spoof_detector.py](services/spoof_detector.py), [services/liveness_check.py](services/liveness_check.py), [routers/payment.py](routers/payment.py), [services/app.py](services/app.py) | AASIST spoof model via SpeechBrain-compatible loading; heuristic liveness checks |
| Speaker Verification | Compares the enrolled voice embedding against the current utterance and returns a similarity decision. | [services/verify_speaker.py](services/verify_speaker.py), [routers/enroll.py](routers/enroll.py), [routers/payment.py](routers/payment.py), [services/app.py](services/app.py) | SpeechBrain `SpeakerRecognition.from_hparams("speechbrain/spkrec-ecapa-voxceleb")`, ECAPA-TDNN |
| STT | Converts the verified audio into text for command interpretation. | [services/speech_command.py](services/speech_command.py) | Whisper (`config.WHISPER_MODEL`) |
| NLP | Extracts payment intent, amount, and recipient from transcribed text. | [services/nlp_parser.py](services/nlp_parser.py) | Rule-based parsing and keyword heuristics |
| Payment | Executes the payment step. The current implementation is a mock/demo executor; the API flow is structured so a real backend can be swapped in later. | [services/payment_handler.py](services/payment_handler.py), [routers/payment.py](routers/payment.py) | Mock UPI/payment simulation today; blockchain integration planned |

## Security Architecture

VoicePay uses layered security instead of relying on a single biometric decision.

- Anti-spoofing blocks replayed, synthetic, and otherwise non-live audio before identity verification.
- Speaker verification checks that the voice belongs to the enrolled user, adding a second biometric gate.
- Encryption protects stored voice embeddings at rest using AES-256-GCM in encrypted `.enc` files.
- Consent is required before enrollment and is stored as a versioned, scoped record in the privacy log.
- Audit logging records authentication outcomes so voice-related decisions can be traced without storing raw audio.

This layered approach reduces the chance that any one failure mode compromises the system:

1. A spoofed clip can be rejected before speaker verification.
2. A real but unauthorized voice can be rejected by the ECAPA similarity check.
3. Enrolled voiceprints remain encrypted on disk.
4. Enrollment is blocked unless consent is present and valid.

## Data Flow & Privacy

The design avoids permanent raw-audio retention.

### Audio lifecycle

1. Audio is captured into a temporary WAV file.
2. VAD trims silence and speech-free regions.
3. SNR validation rejects poor-quality captures early.
4. RNNoise creates a cleaned derivative for downstream stages.
5. Anti-spoofing and speaker verification operate on the processed audio.
6. STT and NLP consume the same transient audio for command understanding.
7. Temporary audio artifacts are deleted after use.

### Enrollment lifecycle

1. The system extracts a speaker embedding from the enrollment clip.
2. The embedding is encrypted with AES-256-GCM.
3. Only the encrypted embedding is kept in `enrolled_voices/*.enc`.
4. The original enrollment WAV is deleted immediately after extraction.

### Storage rules

- No raw enrollment audio is stored permanently.
- Temporary audio is treated as disposable working data.
- Voiceprint data is stored only in encrypted form.
- Consent and audit records are stored separately from biometric embeddings.

Relevant privacy helpers live in [services/privacy_manager.py](services/privacy_manager.py), while enrollment and verification are implemented in [routers/enroll.py](routers/enroll.py) and [services/verify_speaker.py](services/verify_speaker.py).

## Current vs Future Architecture

### Current

- Payment execution is a mock/demo flow implemented by [services/payment_handler.py](services/payment_handler.py).
- The FastAPI router is already structured to enforce security gates before payment execution.
- The current backend is suitable for local demos, integration testing, and incremental hardening.

### Future

- Replace the mock payment executor with blockchain-backed settlement and on-chain/off-chain reconciliation.
- Extend language support beyond the current rule-based and Whisper-driven flow.
- Add stronger multilingual NLP and language-specific prompt generation.
- Expand device and environment handling for more resilient field deployments.

The current code already anticipates parts of this roadmap through router boundaries and optional imports, so future replacements can be introduced without rewriting the full request pipeline.

## Modularity & Extensibility

The codebase is intentionally split into independently replaceable components.

- Audio capture can evolve without changing speaker verification or payment logic.
- Noise suppression can be swapped by keeping the `clean_audio(input_path) -> output_path` contract.
- Anti-spoofing can be improved or replaced as long as it preserves the `check_anti_spoofing(...)` result contract.
- Speaker verification can be upgraded by preserving `extract_embedding()`, `save_embedding()`, `load_embedding()`, and `verify_speaker()`.
- Payment execution can be replaced by a production handler without changing the upstream authentication pipeline.

This modularity makes the system easier to extend in phases:

1. Add a new model behind an existing service boundary.
2. Keep the public function signature stable.
3. Update the router or CLI only if the request/response shape changes.
4. Expand tests around the contract, not the model internals.

## Operational Notes

- FastAPI entrypoint: [main.py](main.py)
- API routers: [routers/enroll.py](routers/enroll.py), [routers/payment.py](routers/payment.py)
- Legacy CLI flow: [services/app.py](services/app.py)
- Test suite: [tests/](tests/)

This document should be updated whenever a new pipeline stage, model swap, or storage policy is introduced. The recommended update pattern is to add the new implementation to the stage table, then revise the Mermaid diagram and privacy notes to match the live flow.