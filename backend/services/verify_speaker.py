"""Speaker verification helpers built around SpeechBrain ECAPA-TDNN.

Security model:
- Enrollment stores encrypted speaker embeddings (``*.enc``) using AES-256-GCM.
- Verification compares ECAPA-TDNN representations of enrolled and test audio.
- Decryption happens in memory only during verification.

The pretrained SpeechBrain model is loaded once at module import time:
    SpeakerRecognition.from_hparams("speechbrain/spkrec-ecapa-voxceleb")
"""

from __future__ import annotations

import base64
import io
import json
import logging
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly
import torch
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from config import SIMILARITY_THRESHOLD
from services.audit_logger import log_voice_auth_attempt

try:
    from services.noise_processor import clean_audio
except ImportError:
    clean_audio = None


logger = logging.getLogger("voicepay.verify")

ENROLLED_DIR = Path("enrolled_voices")
KEY_PATH = ENROLLED_DIR / ".voice_embed.key"
KEYRING_PATH = ENROLLED_DIR / ".voice_embed_keys.json"
KEY_ENV_VAR = "VOICE_EMBEDDING_KEY"
KEY_VERSION_ENV_VAR = "VOICE_EMBEDDING_KEY_VERSION"
KEY_RING_ENV_VAR = "VOICE_EMBEDDING_KEYS"
CURRENT_KEY_VERSION_ENV_VAR = "VOICE_EMBEDDING_CURRENT_VERSION"
NONCE_BYTES = 12
LEGACY_FILE_MAGIC = b"VPE1"
FILE_MAGIC = b"VPE2"
FORMAT_VERSION = 1
HEADER_SIZE = len(FILE_MAGIC) + 1 + 1 + NONCE_BYTES
ECAPA_SOURCE = "speechbrain/spkrec-ecapa-voxceleb"
ECAPA_SIMILARITY_THRESHOLD = float(os.getenv("VOICEPAY_ECAPA_THRESHOLD", str(SIMILARITY_THRESHOLD)))
TARGET_SAMPLE_RATE = 16000
_SYMLINK_FALLBACK_PATCHED = False


def _patch_symlink_fallback() -> None:
    """Windows-safe fallback when symlink privilege is unavailable."""
    global _SYMLINK_FALLBACK_PATCHED
    if _SYMLINK_FALLBACK_PATCHED:
        return

    original = Path.symlink_to

    def _safe_symlink(self: Path, target: str | Path, target_is_directory: bool = False):
        try:
            return original(self, target, target_is_directory=target_is_directory)
        except OSError as exc:
            # WinError 1314: symlink privilege not held.
            if getattr(exc, "winerror", None) != 1314:
                raise

            src = Path(target)
            if self.exists() or self.is_symlink():
                self.unlink(missing_ok=True)
            self.parent.mkdir(parents=True, exist_ok=True)
            if src.is_dir():
                shutil.copytree(src, self, dirs_exist_ok=True)
            else:
                shutil.copy2(src, self)
            logger.warning("Symlink unavailable; copied model artifact instead: %s", self)
            return None

    Path.symlink_to = _safe_symlink  # type: ignore[assignment]
    _SYMLINK_FALLBACK_PATCHED = True


def _load_ecapa_model() -> Any:
    _patch_symlink_fallback()
    # Compatibility shim for newer torchaudio builds where backend APIs
    # like list_audio_backends/set_audio_backend are removed.
    try:
        import torchaudio  # type: ignore

        if not hasattr(torchaudio, "list_audio_backends"):
            torchaudio.list_audio_backends = lambda: ["soundfile"]  # type: ignore[attr-defined]
        if not hasattr(torchaudio, "set_audio_backend"):
            torchaudio.set_audio_backend = lambda _backend: None  # type: ignore[attr-defined]
        if not hasattr(torchaudio, "get_audio_backend"):
            torchaudio.get_audio_backend = lambda: "soundfile"  # type: ignore[attr-defined]
    except Exception:
        pass

    try:
        from speechbrain.inference.speaker import SpeakerRecognition  # speechbrain >= 1.x
    except Exception:
        from speechbrain.pretrained import SpeakerRecognition  # speechbrain 0.5.x

    logger.info("Loading pretrained ECAPA-TDNN model '%s'...", ECAPA_SOURCE)
    model = SpeakerRecognition.from_hparams(ECAPA_SOURCE)
    logger.info("ECAPA-TDNN model loaded and ready.")
    return model


_ECAPA_MODEL: Any | None = None
_ECAPA_UNAVAILABLE_REASON: str | None = None


def _get_ecapa_model() -> Any:
    global _ECAPA_MODEL, _ECAPA_UNAVAILABLE_REASON
    if _ECAPA_UNAVAILABLE_REASON is not None:
        raise RuntimeError(_ECAPA_UNAVAILABLE_REASON)
    if _ECAPA_MODEL is None:
        try:
            _ECAPA_MODEL = _load_ecapa_model()
        except Exception as exc:
            _ECAPA_UNAVAILABLE_REASON = f"ECAPA load failed: {exc}"
            logger.warning("%s", _ECAPA_UNAVAILABLE_REASON)
            raise RuntimeError(_ECAPA_UNAVAILABLE_REASON) from exc
    return _ECAPA_MODEL


def _fallback_embedding_from_waveform(waveform: torch.Tensor) -> np.ndarray:
    """Deterministic non-ECAPA embedding fallback for unsupported environments.

    This keeps enrollment/verification operational when SpeechBrain is unavailable.
    """
    x = waveform.detach().cpu().numpy().astype(np.float32, copy=False)
    if x.size == 0:
        raise ValueError("Empty waveform for fallback embedding")

    # Normalize amplitude to reduce loudness sensitivity.
    peak = np.max(np.abs(x)) + 1e-8
    x = x / peak

    # Fixed-size spectral summary (256 bins) for stable cosine comparison.
    n_fft = 512
    hop = 256
    frames = []
    for i in range(0, max(len(x) - n_fft, 1), hop):
        frame = x[i : i + n_fft]
        if frame.shape[0] < n_fft:
            frame = np.pad(frame, (0, n_fft - frame.shape[0]))
        spec = np.abs(np.fft.rfft(frame))
        frames.append(spec[:256])
    if not frames:
        frames = [np.abs(np.fft.rfft(np.pad(x, (0, max(0, n_fft - len(x))))))[:256]]

    emb = np.mean(np.stack(frames, axis=0), axis=0).astype(np.float32, copy=False)
    norm = np.linalg.norm(emb) + 1e-8
    return (emb / norm).astype(np.float32, copy=False)


def _load_waveform(wav_path: Path) -> torch.Tensor:
    if not wav_path.is_file():
        raise FileNotFoundError(f"Audio file not found: {wav_path}")

    audio, sample_rate = sf.read(str(wav_path), dtype="float32", always_2d=True)
    if audio.shape[1] > 1:
        audio = audio.mean(axis=1, keepdims=True)

    mono = audio[:, 0]
    if sample_rate != TARGET_SAMPLE_RATE:
        mono = resample_poly(mono, TARGET_SAMPLE_RATE, sample_rate).astype(np.float32, copy=False)

    return torch.from_numpy(np.asarray(mono, dtype=np.float32).copy())


def _tensor_to_embedding(raw_embedding: Any) -> np.ndarray:
    if hasattr(raw_embedding, "detach"):
        raw_embedding = raw_embedding.detach()
    if hasattr(raw_embedding, "cpu"):
        raw_embedding = raw_embedding.cpu()
    if hasattr(raw_embedding, "numpy"):
        raw_embedding = raw_embedding.numpy()

    embedding = np.asarray(raw_embedding, dtype=np.float32).reshape(-1)
    if embedding.size == 0:
        raise ValueError("Empty speaker embedding returned by model")
    return embedding


def _debug_verification(
    session_id: str,
    mode: str,
    similarity: float,
    threshold: float,
    passed: bool,
) -> None:
    logger.debug(
        "Speaker verification: session=%s mode=%s similarity=%.6f threshold=%.6f passed=%s",
        session_id,
        mode,
        similarity,
        threshold,
        passed,
    )


def _zeroize_array(arr: np.ndarray | None) -> None:
    if arr is None:
        return
    try:
        arr.fill(0)
    except Exception:
        pass


def _zeroize_bytes(buf: bytearray | None) -> None:
    if buf is None:
        return
    try:
        buf[:] = b"\x00" * len(buf)
    except Exception:
        pass


def _decode_key_b64(encoded: str, source_name: str) -> bytes:
    try:
        key = base64.urlsafe_b64decode(encoded.encode("ascii"))
    except Exception as exc:
        raise ValueError(f"Invalid {source_name}: base64 decode failed") from exc
    if len(key) != 32:
        raise ValueError(f"Invalid {source_name}: expected 32-byte key")
    return key


def _load_legacy_key_if_present() -> bytes | None:
    if not KEY_PATH.exists():
        return None
    key = KEY_PATH.read_bytes()
    if len(key) != 32:
        raise ValueError(f"Invalid key file length: {KEY_PATH}")
    return key


def _parse_env_keyring() -> tuple[int, dict[int, bytes]] | None:
    raw = os.getenv(KEY_RING_ENV_VAR)
    if not raw:
        return None

    keys: dict[int, bytes] = {}
    for item in raw.split(","):
        token = item.strip()
        if not token:
            continue
        parts = token.split(":", 1)
        if len(parts) != 2:
            raise ValueError(f"Invalid {KEY_RING_ENV_VAR} entry: '{token}'")
        version = int(parts[0].strip())
        keys[version] = _decode_key_b64(parts[1].strip(), f"{KEY_RING_ENV_VAR}[{version}]")

    if not keys:
        raise ValueError(f"{KEY_RING_ENV_VAR} is set but no valid keys were parsed")

    current_raw = os.getenv(CURRENT_KEY_VERSION_ENV_VAR)
    current_version = int(current_raw) if current_raw else max(keys)
    if current_version not in keys:
        raise ValueError(f"Current key version {current_version} missing in {KEY_RING_ENV_VAR}")
    return current_version, keys


def _read_keyring_file() -> tuple[int, dict[int, bytes]] | None:
    if not KEYRING_PATH.exists():
        return None
    data = json.loads(KEYRING_PATH.read_text(encoding="utf-8"))
    raw_current = data.get("current_version")
    raw_keys = data.get("keys", {})
    if not isinstance(raw_current, int) or not isinstance(raw_keys, dict):
        raise ValueError(f"Invalid keyring format in {KEYRING_PATH}")

    keys: dict[int, bytes] = {}
    for version_str, encoded in raw_keys.items():
        version = int(version_str)
        if not isinstance(encoded, str):
            raise ValueError(f"Invalid key value for version {version} in {KEYRING_PATH}")
        keys[version] = _decode_key_b64(encoded, f"{KEYRING_PATH}[{version}]")

    if raw_current not in keys:
        raise ValueError(f"Current key version {raw_current} missing in {KEYRING_PATH}")
    return raw_current, keys


def _write_keyring_file(current_version: int, keys: dict[int, bytes]) -> None:
    ENROLLED_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "current_version": current_version,
        "keys": {
            str(version): base64.urlsafe_b64encode(key).decode("ascii")
            for version, key in sorted(keys.items())
        },
    }
    KEYRING_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    try:
        os.chmod(KEYRING_PATH, 0o600)
    except OSError:
        pass


def _load_or_create_keyring() -> tuple[int, dict[int, bytes]]:
    env_keyring = _parse_env_keyring()
    if env_keyring:
        return env_keyring

    file_keyring = _read_keyring_file()
    if file_keyring:
        return file_keyring

    single_env_key = os.getenv(KEY_ENV_VAR)
    if single_env_key:
        version = int(os.getenv(KEY_VERSION_ENV_VAR, "1"))
        return version, {version: _decode_key_b64(single_env_key, KEY_ENV_VAR)}

    legacy_key = _load_legacy_key_if_present()
    if legacy_key is not None:
        keyring = {1: legacy_key}
        _write_keyring_file(current_version=1, keys=keyring)
        return 1, keyring

    ENROLLED_DIR.mkdir(parents=True, exist_ok=True)
    new_key = AESGCM.generate_key(bit_length=256)
    KEY_PATH.write_bytes(new_key)
    try:
        os.chmod(KEY_PATH, 0o600)
    except OSError:
        pass

    keyring = {1: new_key}
    _write_keyring_file(current_version=1, keys=keyring)
    return 1, keyring


def _serialize_embedding(embedding: np.ndarray) -> bytes:
    emb = np.asarray(embedding, dtype=np.float32).reshape(-1)
    if emb.size == 0:
        raise ValueError("Embedding is empty")

    buffer = io.BytesIO()
    np.save(buffer, emb, allow_pickle=False)
    return buffer.getvalue()


def _deserialize_embedding(blob: bytes | bytearray) -> np.ndarray:
    emb = np.load(io.BytesIO(blob), allow_pickle=False).astype(np.float32).reshape(-1)
    if emb.size == 0:
        raise ValueError("Embedding is empty")
    return np.array(emb, dtype=np.float32, copy=True)


def encrypt_embedding(embedding: np.ndarray) -> bytes:
    current_key_version, keys = _load_or_create_keyring()
    key = keys[current_key_version]
    if not (0 <= current_key_version <= 255):
        raise ValueError("Key version must be between 0 and 255 for file encoding")

    aesgcm = AESGCM(key)
    nonce = os.urandom(NONCE_BYTES)
    plaintext = bytearray(_serialize_embedding(embedding))
    try:
        ciphertext = aesgcm.encrypt(nonce, bytes(plaintext), associated_data=FILE_MAGIC)
        return FILE_MAGIC + bytes([FORMAT_VERSION, current_key_version]) + nonce + ciphertext
    finally:
        _zeroize_bytes(plaintext)


def decrypt_embedding(payload: bytes) -> np.ndarray:
    current_key_version, keys = _load_or_create_keyring()

    if payload[: len(FILE_MAGIC)] == FILE_MAGIC:
        if len(payload) <= HEADER_SIZE:
            raise ValueError("Encrypted payload too short")

        format_version = payload[len(FILE_MAGIC)]
        key_version = payload[len(FILE_MAGIC) + 1]
        if format_version != FORMAT_VERSION:
            raise ValueError(f"Unsupported encrypted format version: {format_version}")

        key = keys.get(key_version)
        if key is None:
            raise ValueError(f"No decryption key found for key version: {key_version}")

        nonce_start = len(FILE_MAGIC) + 2
        nonce_end = nonce_start + NONCE_BYTES
        nonce = payload[nonce_start:nonce_end]
        ciphertext = payload[nonce_end:]

        aesgcm = AESGCM(key)
        plaintext = bytearray(aesgcm.decrypt(nonce, ciphertext, associated_data=FILE_MAGIC))
        try:
            return _deserialize_embedding(plaintext)
        finally:
            _zeroize_bytes(plaintext)

    if payload[: len(LEGACY_FILE_MAGIC)] == LEGACY_FILE_MAGIC:
        if len(payload) <= len(LEGACY_FILE_MAGIC) + NONCE_BYTES:
            raise ValueError("Legacy encrypted payload too short")

        nonce_start = len(LEGACY_FILE_MAGIC)
        nonce_end = nonce_start + NONCE_BYTES
        nonce = payload[nonce_start:nonce_end]
        ciphertext = payload[nonce_end:]

        preferred_order = [current_key_version] + [v for v in keys if v != current_key_version]
        for version in preferred_order:
            key = keys[version]
            aesgcm = AESGCM(key)
            try:
                plaintext = bytearray(
                    aesgcm.decrypt(nonce, ciphertext, associated_data=LEGACY_FILE_MAGIC)
                )
            except Exception:
                continue

            try:
                return _deserialize_embedding(plaintext)
            finally:
                _zeroize_bytes(plaintext)

        raise ValueError("Failed to decrypt legacy payload with available keys")

    raise ValueError("Invalid encrypted embedding format")


def extract_embedding(wav_path: str | Path) -> np.ndarray:
    """Extract a normalized speaker embedding from a WAV file using ECAPA-TDNN."""
    wav_path = Path(wav_path)
    if not wav_path.is_file():
        raise FileNotFoundError(f"Audio file not found: {wav_path}")

    waveform = _load_waveform(wav_path)

    with torch.no_grad():
        embedding = _get_ecapa_model().encode_batch(waveform.unsqueeze(0))
    return _tensor_to_embedding(embedding)


def save_embedding(embedding: np.ndarray, enc_path: str | Path) -> None:
    enc_path = Path(enc_path)
    enc_path.parent.mkdir(parents=True, exist_ok=True)
    enc_path.write_bytes(encrypt_embedding(embedding))


def load_embedding(enc_path: str | Path) -> np.ndarray:
    enc_path = Path(enc_path)
    if not enc_path.is_file():
        raise FileNotFoundError(f"Encrypted embedding not found: {enc_path}")
    return decrypt_embedding(enc_path.read_bytes())


def _cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    numerator = float(np.dot(a, b))
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    return numerator / denom if denom > 0 else 0.0


def _verify_from_emb_and_wav(
    enrolled_embedding: np.ndarray,
    test_audio_path: str | Path,
    threshold: float,
) -> tuple[float, bool]:
    emb_test = extract_embedding(test_audio_path)
    best_similarity = 0.0
    try:
        best_similarity = _cosine_similarity(enrolled_embedding, emb_test)
    finally:
        _zeroize_array(emb_test)

    # If initial score is low, evaluate voiced chunks and keep the best score.
    # This reduces false rejects when command audio has long silence/noise segments.
    if best_similarity < threshold:
        wav = Path(test_audio_path)
        audio, sr = sf.read(str(wav), dtype="float32", always_2d=True)
        mono = audio[:, 0] if audio.shape[1] else audio.reshape(-1)

        if sr != TARGET_SAMPLE_RATE:
            mono = resample_poly(mono, TARGET_SAMPLE_RATE, sr).astype(np.float32, copy=False)
            sr = TARGET_SAMPLE_RATE

        window = int(2.0 * sr)
        hop = int(1.0 * sr)
        if mono.size >= window:
            for start in range(0, mono.size - window + 1, hop):
                chunk = mono[start:start + window]
                rms = float(np.sqrt(np.mean(np.square(chunk))) + 1e-12)
                if rms < 0.01:
                    continue

                tmp_path = None
                try:
                    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                        tmp_path = Path(tmp.name)
                    sf.write(str(tmp_path), chunk, sr)
                    emb_chunk = extract_embedding(tmp_path)
                    try:
                        best_similarity = max(best_similarity, _cosine_similarity(enrolled_embedding, emb_chunk))
                    finally:
                        _zeroize_array(emb_chunk)
                except Exception:
                    continue
                finally:
                    if tmp_path is not None:
                        try:
                            tmp_path.unlink(missing_ok=True)
                        except Exception:
                            pass

    return best_similarity, best_similarity >= threshold


def _prepare_verification_audio(audio_path: Path) -> tuple[Path, bool]:
    if clean_audio is None:
        return audio_path, False

    if audio_path.stem.endswith("_clean"):
        return audio_path, False

    try:
        cleaned = Path(clean_audio(audio_path))
        if cleaned.is_file() and cleaned != audio_path:
            return cleaned, True
    except Exception as exc:
        logger.warning("Noise cleaning failed for verification (%s); using raw audio", exc)

    return audio_path, False


def verify_speaker(arg1: str | Path, arg2: str | Path, threshold: float = ECAPA_SIMILARITY_THRESHOLD) -> Any:
    """Verify speaker across API and legacy call patterns.

    Supported patterns:
    1) API flow: verify_speaker(test_wav_path, user_id) -> {"similarity", "passed"}
    2) Legacy WAV vs WAV: verify_speaker(enrolled_wav_path, test_wav_path) -> (similarity, passed)
    3) Legacy ENC vs WAV: verify_speaker(enrolled_enc_path, test_wav_path) -> (similarity, passed)
    """
    a = Path(arg1)
    b = Path(arg2)

    def _audit(session_id: str, similarity: float, passed: bool, mode: str) -> None:
        log_voice_auth_attempt(
            session_id=session_id,
            similarity_score=similarity,
            passed=passed,
            metadata={"mode": mode},
        )

    if b.suffix.lower() == ".wav" and b.exists():
        if not b.is_file():
            raise FileNotFoundError(f"Test audio not found: {b}")

        test_wav, delete_after = _prepare_verification_audio(b)

        if a.suffix.lower() == ".enc":
            enrolled_emb = load_embedding(a)
            try:
                similarity, passed = _verify_from_emb_and_wav(enrolled_emb, test_wav, threshold)
                _debug_verification(str(a.stem), "legacy_enc_vs_wav", similarity, threshold, passed)
                _audit(session_id=str(a.stem), similarity=similarity, passed=passed, mode="legacy_enc_vs_wav")
                return similarity, passed
            finally:
                _zeroize_array(enrolled_emb)
                if delete_after:
                    try:
                        test_wav.unlink(missing_ok=True)
                    except Exception:
                        pass

        if not a.is_file():
            raise FileNotFoundError(f"Enrolled audio not found: {a}")

        score, _ = _get_ecapa_model().verify_files(str(a), str(test_wav))
        similarity = 1.0 - float(score)
        passed = similarity >= threshold

        _debug_verification(str(a.stem), "legacy_wav_vs_wav", similarity, threshold, passed)
        _audit(session_id=str(a.stem), similarity=similarity, passed=passed, mode="legacy_wav_vs_wav")
        if delete_after:
            try:
                test_wav.unlink(missing_ok=True)
            except Exception:
                pass
        return similarity, passed

    test_wav = a
    user_id = str(arg2)
    if not test_wav.is_file():
        raise FileNotFoundError(f"Test audio not found: {test_wav}")

    if _ECAPA_UNAVAILABLE_REASON is not None:
        raise RuntimeError(_ECAPA_UNAVAILABLE_REASON)

    test_wav_to_verify, delete_after = _prepare_verification_audio(test_wav)

    enc_path = ENROLLED_DIR / f"{user_id}.enc"
    enrolled_emb = load_embedding(enc_path)
    try:
        similarity, passed = _verify_from_emb_and_wav(enrolled_emb, test_wav_to_verify, threshold)
        _debug_verification(user_id, "api_user_id", similarity, threshold, passed)
        _audit(session_id=user_id, similarity=similarity, passed=passed, mode="api_user_id")
        return {"similarity": similarity, "passed": passed}
    finally:
        _zeroize_array(enrolled_emb)
        if delete_after:
            try:
                test_wav_to_verify.unlink(missing_ok=True)
            except Exception:
                pass


__all__ = [
    "ECAPA_SIMILARITY_THRESHOLD",
    "decrypt_embedding",
    "encrypt_embedding",
    "extract_embedding",
    "load_embedding",
    "save_embedding",
    "verify_speaker",
]