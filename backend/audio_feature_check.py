from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

import config


def _status_from_bool(value: bool) -> str:
    return "passed" if value else "failed"


def _print_section(title: str) -> None:
    print(f"\n=== {title} ===")


def _print_check(name: str, status: str, detail: str = "") -> None:
    tag = {
        "passed": "PASS",
        "failed": "FAIL",
        "error": "ERROR",
        "skipped": "SKIP",
    }.get(status, status.upper())
    suffix = f" | {detail}" if detail else ""
    print(f"[{tag}] {name}{suffix}")


def _serialize_match(contact: Any) -> dict[str, Any]:
    return {
        "name": getattr(contact, "name", None),
        "upi_id": getattr(contact, "upi_id", None),
        "phone": getattr(contact, "phone", None),
        "aliases": getattr(contact, "aliases", []),
    }


def _say(language: str, prompt_key: str) -> None:
    from services.tts_engine import speak
    from services.voice_prompts import get_prompt

    config.LANGUAGE = language if language in {"en", "hi"} else "en"
    speak(get_prompt(prompt_key, language))


def _clear_temp_audio_cache() -> None:
    temp_dir = Path("temp_audio")
    if not temp_dir.is_dir():
        return

    for wav_path in temp_dir.glob("*.wav"):
        try:
            wav_path.unlink()
        except Exception:
            pass


def _enroll_voice(user_id: str, language: str, seconds: int) -> Path:
    from services.record_audio import record_audio
    from services.verify_speaker import extract_embedding, save_embedding

    enroll_path = Path("temp_audio") / f"enroll_{user_id}_{int(time.time())}.wav"
    print("\n=== Voice Enrollment ===")
    _say(language, "welcome_enrollment")
    _say(language, "say_authorize_voicepay")
    print("  Say your enrollment phrase now. Example: 'Authorize VoicePay'.")
    record_audio(duration_seconds=seconds, output_path=enroll_path, snr_threshold_db=3.0)

    encrypted_path = Path("enrolled_voices") / f"{user_id}.enc"
    embedding = extract_embedding(enroll_path)
    try:
        save_embedding(embedding, encrypted_path)
    finally:
        try:
            enroll_path.unlink(missing_ok=True)
        except Exception:
            pass

    print(f"  Enrollment saved to: {encrypted_path}")
    return encrypted_path


def _record_clarification(language: str, attempt: int) -> str:
    from services.record_audio import record_audio
    from services.speech_command import transcribe_command

    clarify_path = Path("temp_audio") / f"clarification_{int(time.time())}_{attempt}.wav"
    _say(language, "clarify_contact")
    print(f"  Please say which contact you mean. Attempt {attempt}/2...")
    record_audio(duration_seconds=5, output_path=clarify_path, snr_threshold_db=3.0)
    heard = transcribe_command(clarify_path, language=None if language == "auto" else language)
    print(f"  Heard clarification: '{heard}'")
    return heard


def _resolve_ambiguous_contact(recipient_query: str, language: str) -> Any | None:
    from services.contact_matcher import clarify_from_candidates, find_contacts

    candidates = find_contacts(recipient_query)
    if not candidates:
        print(f"  No contact found for '{recipient_query}'.")
        return None

    if len(candidates) == 1:
        return candidates[0]

    print(f"  Multiple contacts found for '{recipient_query}':")
    for index, contact in enumerate(candidates, start=1):
        print(f"    {index}. {contact.name} ({contact.upi_id})")

    for attempt in range(1, 3):
        heard = _record_clarification(language, attempt)
        chosen = clarify_from_candidates(heard, candidates)
        if chosen is not None:
            print(f"  Clarified contact: {chosen.name} ({chosen.upi_id})")
            return chosen
        if attempt < 2:
            print("  Could not resolve that name. Please try again.")

    print("  Could not resolve the contact after 2 attempts.")
    return None


def _run_payment_flow(report: dict[str, Any], language: str) -> None:
    speech = report.get("checks", {}).get("speech_nlp", {})
    if not speech or speech.get("status") != "passed" or not speech.get("complete"):
        return

    recipient = speech.get("recipient")
    amount = speech.get("amount")
    if recipient is None or amount is None:
        return

    _print_section("Recipient Clarification")
    chosen = _resolve_ambiguous_contact(str(recipient), language)
    if chosen is None:
        report["payment"] = {
            "status": "error",
            "error": f"Could not resolve recipient '{recipient}'",
        }
        _print_check("payment", "error", f"could not resolve '{recipient}'")
        return

    _print_section("Confirmation Phrase")
    try:
        from services.voice_challenge import run_voice_challenge

        _say(language, "confirm_phrase_intro")

        challenge_result = run_voice_challenge(Path("temp_audio"), language)
    except Exception as exc:
        report["payment"] = {
            "status": "error",
            "error": str(exc),
        }
        _print_check("phrase_confirmation", "error", str(exc))
        return

    report["payment"] = {
        "status": "passed" if challenge_result.passed else "failed",
        "challenge_phrase": challenge_result.challenge_phrase,
        "heard_phrase": challenge_result.heard_phrase,
        "similarity": challenge_result.similarity,
        "attempts_used": challenge_result.attempts_used,
        "recipient": getattr(chosen, "name", None),
        "upi_id": getattr(chosen, "upi_id", None),
        "amount": amount,
    }
    _print_check(
        "phrase_confirmation",
        _status_from_bool(challenge_result.passed),
        f"similarity={challenge_result.similarity:.2f}",
    )

    if not challenge_result.passed:
        return

    _print_section("Payment Execution")
    try:
        from services.payment_handler import execute_payment

        payment_result = execute_payment(int(amount), chosen)
        report["payment"].update(
            {
                "payment_status": "passed" if payment_result.success else "failed",
                "reference_id": payment_result.reference_id,
                "message": payment_result.message,
            }
        )
        _print_check(
            "payment",
            _status_from_bool(payment_result.success),
            f"ref={payment_result.reference_id} msg={payment_result.message}",
        )
    except Exception as exc:
        report["payment"].update({"payment_status": "error", "error": str(exc)})
        _print_check("payment", "error", str(exc))


def run_feature_checks(
    audio_path: Path,
    language: str,
    user_id: str | None,
    enrolled_file: Path | None,
    run_transcription: bool,
    run_voiceprint: bool,
) -> dict[str, Any]:
    report: dict[str, Any] = {
        "audio": str(audio_path),
        "language": language,
        "timestamp": int(time.time()),
        "checks": {},
        "overall": "unknown",
    }

    session_id = f"feature-check-{int(time.time())}"

    _print_section("Anti-spoofing and Liveness")
    try:
        from services.liveness_check import check_liveness

        liveness = check_liveness(audio_path)
        liveness_status = _status_from_bool(liveness.passed)
        report["checks"]["liveness"] = {
            "status": liveness_status,
            "score": liveness.score,
            "reason": liveness.reason,
            "details": liveness.details,
        }
        _print_check("liveness", liveness_status, f"score={liveness.score:.2f}")
    except Exception as exc:
        report["checks"]["liveness"] = {
            "status": "error",
            "error": str(exc),
        }
        _print_check("liveness", "error", str(exc))

    try:
        from services.anti_spoofing import check_anti_spoofing

        anti_spoof = check_anti_spoofing(audio_path, use_prefilter=True, session_id=session_id)
        anti_spoof_status = _status_from_bool(anti_spoof.passed)
        report["checks"]["anti_spoofing"] = {
            "status": anti_spoof_status,
            "score": anti_spoof.score,
            "reason": anti_spoof.reason,
            "stage": anti_spoof.stage,
        }
        _print_check(
            "anti_spoofing",
            anti_spoof_status,
            f"stage={anti_spoof.stage} score={anti_spoof.score:.2f}",
        )
    except Exception as exc:
        report["checks"]["anti_spoofing"] = {
            "status": "error",
            "error": str(exc),
        }
        _print_check("anti_spoofing", "error", str(exc))

    _print_section("Tone Analysis")
    try:
        from services.tone_analyzer import analyze_tone

        tone = analyze_tone(audio_path)
        tone_status = _status_from_bool(tone.is_normal)
        report["checks"]["tone"] = {
            "status": tone_status,
            "score": tone.score,
            "flags": tone.flags,
            "features": tone.features,
        }
        flag_text = ", ".join(tone.flags) if tone.flags else "no flags"
        _print_check("tone", tone_status, flag_text)
    except Exception as exc:
        report["checks"]["tone"] = {
            "status": "error",
            "error": str(exc),
        }
        _print_check("tone", "error", str(exc))

    if run_transcription:
        _print_section("Speech and NLP")
        try:
            from services.nlp_parser import parse_command
            from services.speech_command import transcribe_command

            lang = None if language == "auto" else language
            transcript = transcribe_command(audio_path, language=lang)
            parsed = parse_command(transcript)

            nlp_payload: dict[str, Any] = {
                "status": "passed",
                "transcript": transcript,
                "intent": parsed.intent,
                "amount": parsed.amount,
                "recipient": parsed.recipient,
                "currency": parsed.currency,
                "confidence": parsed.confidence,
                "complete": parsed.is_complete(),
            }

            _print_check("transcription", "passed", transcript or "(empty transcript)")
            _print_check(
                "nlp_parse",
                "passed" if parsed.is_complete() else "failed",
                f"intent={parsed.intent} amount={parsed.amount} recipient={parsed.recipient}",
            )

            if parsed.recipient:
                try:
                    from services.contact_matcher import find_contacts

                    matches = find_contacts(parsed.recipient)
                    nlp_payload["contact_matches"] = [_serialize_match(contact) for contact in matches]
                    _print_check("contact_match", "passed", f"matches={len(matches)}")
                except Exception as exc:
                    nlp_payload["contact_match_error"] = str(exc)
                    _print_check("contact_match", "error", str(exc))

            report["checks"]["speech_nlp"] = nlp_payload
        except Exception as exc:
            report["checks"]["speech_nlp"] = {
                "status": "error",
                "error": str(exc),
            }
            _print_check("speech_nlp", "error", str(exc))
    else:
        report["checks"]["speech_nlp"] = {
            "status": "skipped",
            "reason": "disabled by --skip-transcription",
        }
        _print_check("speech_nlp", "skipped", "disabled by --skip-transcription")

    if run_voiceprint:
        _print_section("Voiceprint Verification")
        if not user_id and not enrolled_file:
            report["checks"]["voiceprint"] = {
                "status": "skipped",
                "reason": "provide --user-id or --enrolled-file",
            }
            _print_check("voiceprint", "skipped", "provide --user-id or --enrolled-file")
        else:
            try:
                from services.verify_speaker import verify_speaker

                if enrolled_file:
                    raw_result = verify_speaker(enrolled_file, audio_path)
                else:
                    raw_result = verify_speaker(audio_path, user_id)

                if isinstance(raw_result, tuple):
                    similarity, passed = raw_result
                else:
                    similarity = raw_result.get("similarity", 0.0)
                    passed = bool(raw_result.get("passed", False))

                vp_status = _status_from_bool(passed)
                report["checks"]["voiceprint"] = {
                    "status": vp_status,
                    "similarity": similarity,
                    "passed": passed,
                }
                _print_check("voiceprint", vp_status, f"similarity={similarity:.3f}")
            except Exception as exc:
                report["checks"]["voiceprint"] = {
                    "status": "error",
                    "error": str(exc),
                }
                _print_check("voiceprint", "error", str(exc))
    else:
        report["checks"]["voiceprint"] = {
            "status": "skipped",
            "reason": "disabled by --skip-voiceprint",
        }
        _print_check("voiceprint", "skipped", "disabled by --skip-voiceprint")

    statuses = [entry.get("status") for entry in report["checks"].values()]
    if any(status == "failed" for status in statuses):
        report["overall"] = "failed"
    elif any(status == "error" for status in statuses):
        report["overall"] = "error"
    elif all(status in {"passed", "skipped"} for status in statuses):
        report["overall"] = "passed"
    else:
        report["overall"] = "unknown"

    return report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run VoicePay feature checks on a single audio file.",
    )
    parser.add_argument("audio", type=Path, nargs="?", help="Path to input WAV file")
    parser.add_argument(
        "--record",
        type=int,
        metavar="SECONDS",
        help="Record live microphone input for N seconds before running checks",
    )
    parser.add_argument(
        "--record-output",
        type=Path,
        help="Optional output WAV path for live recording",
    )
    parser.add_argument(
        "--record-snr-threshold",
        type=float,
        default=10.0,
        help="Minimum SNR (dB) required for live recording (default: 10.0)",
    )
    parser.add_argument(
        "--list-devices",
        action="store_true",
        help="List available microphone input devices and exit",
    )
    parser.add_argument(
        "--language",
        choices=["auto", "en", "hi"],
        default="auto",
        help="Language hint for transcription (default: auto)",
    )
    parser.add_argument(
        "--user-id",
        help="Enrolled user ID for voiceprint verification",
    )
    parser.add_argument(
        "--enrolled-file",
        type=Path,
        help="Path to enrolled .enc or .wav file for voiceprint verification",
    )
    parser.add_argument(
        "--skip-transcription",
        action="store_true",
        help="Skip Whisper transcription + NLP parsing",
    )
    parser.add_argument(
        "--skip-voiceprint",
        action="store_true",
        help="Skip speaker verification",
    )
    parser.add_argument(
        "--json-output",
        type=Path,
        help="Optional path to save JSON report",
    )
    parser.add_argument(
        "--disable-numba-jit",
        action="store_true",
        help="Set NUMBA_DISABLE_JIT=1 for faster startup on some Windows setups",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    if args.disable_numba_jit:
        os.environ.setdefault("NUMBA_DISABLE_JIT", "1")

    if args.list_devices:
        try:
            from services.record_audio import list_input_devices

            list_input_devices()
            return 0
        except Exception as exc:
            print(f"Could not list input devices: {exc}")
            return 1

    if args.record is not None and args.audio is not None:
        print("Provide either an audio file path or --record, not both.")
        return 1

    if args.record is None and args.audio is None:
        print("Provide an audio file path, or use --record SECONDS for live microphone input.")
        return 1

    if args.record is not None:
        try:
            from services.record_audio import record_audio

            if not args.user_id:
                args.user_id = input("Enter user ID for enrollment and payment: ").strip()
                if not args.user_id:
                    print("User ID is required.")
                    return 1

            _clear_temp_audio_cache()
            _enroll_voice(args.user_id, args.language, args.record)

            output_path = args.record_output or Path("temp_audio") / f"payment_{int(time.time())}.wav"
            print("\n=== Payment Command Capture ===")
            _say(args.language, "say_command")
            print("  Say your payment command now. Example: 'Send 500 rupees to Aman'.")
            rec = record_audio(
                duration_seconds=args.record,
                output_path=output_path,
                snr_threshold_db=args.record_snr_threshold,
            )
            audio_path = Path(str(rec["audio_path"]))
            print(f"Recorded payment command: {audio_path}")
        except Exception as exc:
            print(f"Live recording failed: {exc}")
            return 1
    else:
        audio_path = args.audio
        if not audio_path.is_file():
            print(f"Input audio file not found: {audio_path}")
            return 1

    report = run_feature_checks(
        audio_path=audio_path,
        language=args.language,
        user_id=args.user_id,
        enrolled_file=args.enrolled_file,
        run_transcription=not args.skip_transcription,
        run_voiceprint=not args.skip_voiceprint,
    )

    if args.record is not None:
        _run_payment_flow(report, args.language)

    print("\n=== Final Report ===")
    print(json.dumps(report, indent=2, ensure_ascii=False))

    if args.json_output:
        args.json_output.parent.mkdir(parents=True, exist_ok=True)
        args.json_output.write_text(
            json.dumps(report, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        print(f"\nSaved report to: {args.json_output}")

    return 0 if report["overall"] in {"passed", "failed"} else 2


if __name__ == "__main__":
    sys.exit(main())
