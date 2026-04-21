"""Legacy VoicePay CLI flow.

This module powers the terminal-based demo flow and is separate from the
FastAPI server entry point in `main.py`.
"""

from pathlib import Path
import uuid

import config

# Support both execution modes:
# 1) `python -m services.app` (package imports)
# 2) `python services/app.py` (direct script imports)
try:
    from .contact_matcher import find_contacts, clarify_from_candidates
    from .anti_spoofing import check_anti_spoofing
    from .language_select import select_language
    from .nlp_parser import parse_command
    from .payment_handler import execute_payment
    from .record_audio import record_audio
    from .speech_command import transcribe_command
    from .tone_analyzer import analyze_tone
    from .transaction_logger import log_transaction, print_transaction_history
    from .tts_engine import speak
    from .verify_speaker import verify_speaker
    from .voice_challenge import run_voice_challenge
    from .voice_prompts import get_prompt
except ImportError:
    from contact_matcher import find_contacts, clarify_from_candidates
    from anti_spoofing import check_anti_spoofing
    from language_select import select_language
    from nlp_parser import parse_command
    from payment_handler import execute_payment
    from record_audio import record_audio
    from speech_command import transcribe_command
    from tone_analyzer import analyze_tone
    from transaction_logger import log_transaction, print_transaction_history
    from tts_engine import speak
    from verify_speaker import verify_speaker
    from voice_challenge import run_voice_challenge
    from voice_prompts import get_prompt


BASE_DIR      = Path(__file__).resolve().parent
AUDIO_DIR     = BASE_DIR / "audio"
ENROLLED_PATH = AUDIO_DIR / "enrolled_user.enc"
TEST_PATH     = AUDIO_DIR / "test_input.wav"

# ── Terminal color codes ──────────────────────────────────────────────────────
GREEN  = "\033[92m"
RED    = "\033[91m"
YELLOW = "\033[93m"
CYAN   = "\033[96m"
BOLD   = "\033[1m"
DIM    = "\033[2m"
RESET  = "\033[0m"

PASS   = f"{GREEN}[PASS]{RESET}"
FAIL   = f"{RED}[FAIL]{RESET}"
INFO   = f"{CYAN}[INFO]{RESET}"
WARN   = f"{YELLOW}[WARN]{RESET}"


def _header(step: str, title: str) -> None:
    print(f"\n{BOLD}{'═'*52}{RESET}")
    print(f"{BOLD}  {step}  {title}{RESET}")
    print(f"{BOLD}{'═'*52}{RESET}")


def _print_check(label: str, passed: bool, detail: str = "") -> None:
    status = PASS if passed else FAIL
    detail_str = f"  {DIM}{detail}{RESET}" if detail else ""
    print(f"  {status} {label}{detail_str}")


def _ask_clarification(candidates: list, language: str):
    names = [c.name for c in candidates]

    # Build a clear prompt that tells the user exactly what to say
    if language == "hi":
        name_list = " या ".join(names)
        question  = f"कौन सा contact? {name_list}? पूरा नाम बोलिए।"
        hint      = f"Hint: {'  / '.join(names)} में से एक बोलिए"
    else:
        name_list = " or ".join(names)
        question  = f"Which contact? {name_list}? Please say the full name."
        hint      = f"Hint: say one of: {' / '.join(names)}"

    print(f"  {INFO} Multiple contacts found: {names}")
    print(f"  {WARN} {hint}")
    speak(question)

    clarify_path = AUDIO_DIR / "clarification.wav"

    for attempt in range(1, 3):   # 2 attempts
        print(f"  {INFO} Clarification attempt {attempt}/2 — listening 5s...")
        record_audio(duration_seconds=5, output_path=clarify_path)
        clarified = transcribe_command(clarify_path, language=language)
        print(f"  {INFO} Heard: '{clarified}'")

        chosen = clarify_from_candidates(clarified, candidates)
        if chosen:
            speak(f"ठीक है, {chosen.name} को भेजा जा रहा है।" if language == "hi"
                  else f"OK, sending to {chosen.name}.")
            print(f"  {PASS} Clarified → {chosen.name}")
            return chosen

        if attempt < 2:
            speak(f"समझ नहीं आया। दोबारा बोलिए: {name_list}" if language == "hi"
                  else f"Did not catch that. Please say: {name_list}")

    speak("Contact confirm नहीं हो सका। Transaction cancel किया जा रहा है।" if language == "hi"
          else "Could not confirm contact. Transaction cancelled.")
    print(f"  {FAIL} Could not resolve contact after 2 attempts.")
    return None


def run_transaction(language: str) -> bool:
    auth_session_id = str(uuid.uuid4())

    # ── Step 1: Record voice command ──────────────────────────────────────
    _header("STEP 1", "Voice Command Capture")
    if language == "hi":
        speak("कृपया अपना payment command बोलिए। जैसे: अमन को पाँच सौ रुपये भेजो।")
        print(f"  {INFO} Say e.g.: 'Aman ko paanch sau rupaye bhejo'")
    else:
        speak(get_prompt("say_command", language))
        print(f"  {INFO} Say e.g.: 'Send 500 rupees to Aman'")
    speak(get_prompt("recording_start", language))
    record_audio(duration_seconds=config.RECORD_SECONDS, output_path=TEST_PATH)
    print(f"  {INFO} Audio captured → {TEST_PATH.name}")

    # ── Step 2a: Anti-Spoofing Gate ──────────────────────────────────────
    _header("STEP 2a", "Anti-Spoofing Check")
    speak(get_prompt("processing", language))

    anti_spoof = check_anti_spoofing(TEST_PATH, session_id=auth_session_id)
    print(f"  {INFO} Stage         : {anti_spoof.stage}")
    print(f"  {INFO} Score         : {anti_spoof.score:.2f}")
    print(f"  {INFO} Verdict       : {anti_spoof.reason}")
    print()
    _print_check(
        "Anti-spoofing",
        anti_spoof.passed,
        f"stage={anti_spoof.stage} score={anti_spoof.score:.2f}"
    )

    if not anti_spoof.passed:
        speak("आवाज़ spoof जैसी लगी। कृपया दोबारा बोलिए।" if language == "hi"
              else "Spoof-like audio detected. Please try again.")
        print(f"\n  {FAIL} AUTHENTICATION BLOCKED at anti-spoofing gate.")
        return False

    # ── Step 2b: Tone & Behavior Analysis ────────────────────────────────
    _header("STEP 2b", "Voice Behavior & Tone Analysis")
    tone = analyze_tone(TEST_PATH)

    print(f"  {INFO} Pitch mean     : {tone.features.get('pitch_mean_hz', '?')} Hz")
    print(f"  {INFO} Pitch variance : {tone.features.get('pitch_variance', '?')}")
    print(f"  {INFO} Speaking rate  : {tone.features.get('speaking_rate', '?')}")
    print(f"  {INFO} Energy range   : {tone.features.get('energy_range_db', '?')} dB")
    print(f"  {INFO} Voiced ratio   : {tone.features.get('voiced_ratio', '?')}")
    print()

    if tone.flags:
        for flag in tone.flags:
            print(f"  {WARN} Flag: {flag}")
    else:
        print(f"  {INFO} No anomalies detected.")

    _print_check(
        "Tone analysis",
        tone.is_normal,
        f"score={tone.score:.2f}"
    )

    if not tone.is_normal:
        speak("आवाज़ में कुछ असामान्य लगा। Authentication सफल नहीं हुई।" if language == "hi"
              else "Abnormal tone detected. Authentication failed.")
        print(f"\n  {FAIL} AUTHENTICATION BLOCKED at tone analysis.")
        return False

    # ── Step 2c: Voiceprint Verification ─────────────────────────────────
    _header("STEP 2c", "Voiceprint Verification")
    if not ENROLLED_PATH.is_file():
        print(f"  {FAIL} No enrolled voice file found. Run enroll_user.py first.")
        speak("कोई enrolled आवाज़ नहीं मिली। पहले enroll करें।" if language == "hi"
              else "No enrolled voice found. Please run enroll_user.py first.")
        return False

    similarity, speaker_verified = verify_speaker(ENROLLED_PATH, TEST_PATH)

    bar_len    = 30
    filled     = int(similarity * bar_len)
    bar        = "█" * filled + "░" * (bar_len - filled)
    color      = GREEN if speaker_verified else RED
    print(f"  {INFO} Similarity score : {color}{similarity:.3f}{RESET}  [{bar}]")
    print(f"  {INFO} Threshold        : {config.SIMILARITY_THRESHOLD}")
    print()
    _print_check(
        "Speaker identity",
        speaker_verified,
        f"similarity={similarity:.3f} vs threshold={config.SIMILARITY_THRESHOLD}"
    )

    if not speaker_verified:
        speak(get_prompt("voice_auth_failed_retry", language))
        print(f"\n  {FAIL} AUTHENTICATION BLOCKED — voice does not match enrolled user.")
        return False

    speak(get_prompt("verified", language))

    # ── Step 3: STT + NLP ────────────────────────────────────────────────
    _header("STEP 3", "Speech-to-Text + NLP Parsing")
    raw_text = transcribe_command(TEST_PATH, language=language)
    print(f"  {INFO} Transcribed : '{raw_text}'")

    parsed = parse_command(raw_text)
    print(f"  {INFO} Intent      : {parsed.intent}")
    print(f"  {INFO} Amount      : {parsed.amount}")
    print(f"  {INFO} Recipient   : {parsed.recipient}")
    conf_color = GREEN if parsed.confidence >= 0.8 else YELLOW if parsed.confidence >= 0.5 else RED
    print(f"  {INFO} Confidence  : {conf_color}{parsed.confidence:.2f}{RESET}")

    _print_check("Command parsed", parsed.is_complete(), parsed.summary())

    if parsed.intent == "unknown":
        speak("आपका command समझ नहीं आया। कृपया दोबारा बोलिए।" if language == "hi"
              else "Command not understood. Please try again.")
        return False

    if parsed.intent == "balance":
        speak("Balance check feature जल्द आएगा।" if language == "hi"
              else "Balance check coming soon.")
        return True

    if parsed.amount is None:
        speak("कृपया amount स्पष्ट रूप से बोलिए।" if language == "hi"
              else "Please say the amount clearly.")
        return False

    if parsed.recipient is None:
        speak("कृपया recipient का नाम स्पष्ट रूप से बोलिए।" if language == "hi"
              else "Please say the recipient name clearly.")
        return False

    speak(
        f"{parsed.recipient} को {parsed.amount} रुपये — यही समझा।"
        if language == "hi"
        else f"I heard: send {parsed.amount} rupees to {parsed.recipient}."
    )

    # ── Step 4: Contact Matching ──────────────────────────────────────────
    _header("STEP 4", "Contact Matching & UPI Verification")
    matches = find_contacts(parsed.recipient)
    print(f"  {INFO} Query         : '{parsed.recipient}'")
    print(f"  {INFO} Matches found : {len(matches)}")

    if not matches:
        speak(f"{parsed.recipient} का contact नहीं मिला।" if language == "hi"
              else f"No contact found for {parsed.recipient}.")
        _print_check("Contact lookup", False, "no match found")
        return False

    if len(matches) == 1:
        chosen = matches[0]
        _print_check("Contact lookup", True, f"auto-selected → {chosen.name}")
        speak(f"{chosen.name} को भेजा जा रहा है।" if language == "hi"
              else f"Sending to {chosen.name}.")
    else:
        chosen = _ask_clarification(matches, language)
        if chosen is None:
            return False

    print(f"  {INFO} UPI ID        : {chosen.upi_id}")
    print(f"  {INFO} Phone         : {chosen.phone}")
    _print_check("UPI ID verification", True, f"{chosen.upi_id}")
    speak("UPI ID verify हो गई।" if language == "hi" else "UPI ID verified.")

    # ── Step 5: Voice Challenge ───────────────────────────────────────────
    _header("STEP 5", "Voice Challenge  (Phrase OTP)")
    print(f"  {INFO} A random phrase will be spoken. Repeat it exactly.")
    print(f"  {INFO} This changes every transaction — cannot be replayed.")

    if language == "hi":
        speak("Payment से पहले एक security phrase verify करना होगा।")
    else:
        speak("Before payment, we need to verify a security phrase.")

    challenge_result = run_voice_challenge(AUDIO_DIR, language)

    print()
    print(f"  {INFO} Phrase given  : '{challenge_result.challenge_phrase}'")
    print(f"  {INFO} Phrase heard  : '{challenge_result.heard_phrase}'")
    sim_color = GREEN if challenge_result.similarity >= 0.70 else RED
    print(f"  {INFO} Similarity    : {sim_color}{challenge_result.similarity:.2f}{RESET}  (threshold: 0.70)")
    print(f"  {INFO} Attempts used : {challenge_result.attempts_used}")
    print()
    _print_check("Phrase challenge", challenge_result.passed,
                 f"similarity={challenge_result.similarity:.2f}")

    if not challenge_result.passed:
        speak("Security challenge सफल नहीं हुई। Transaction cancel किया जा रहा है।" if language == "hi"
              else "Security challenge failed. Transaction cancelled.")
        print(f"\n  {FAIL} AUTHENTICATION BLOCKED — phrase not matched.")
        return False

    # ── Step 6: Final Confirmation ────────────────────────────────────────
    _header("STEP 6", "Payment Confirmation")
    confirm_prompt = (
        f"क्या आप {chosen.name} को {parsed.amount} रुपये भेजना चाहते हैं? हाँ बोलिए।"
        if language == "hi"
        else f"Confirm: send {parsed.amount} rupees to {chosen.name}? Say yes."
    )
    speak(confirm_prompt)
    print(f"  {INFO} {confirm_prompt}")

    confirm_path = AUDIO_DIR / "confirmation.wav"
    record_audio(duration_seconds=3, output_path=confirm_path)
    confirm_heard = transcribe_command(confirm_path, language=language)
    print(f"  {INFO} Heard: '{confirm_heard}'")

    yes_words = ["yes", "haan", "ha", "han", "confirm", "ok", "okay", "bilkul", "theek"]
    confirmed = any(w in confirm_heard.lower() for w in yes_words)
    _print_check("User confirmation", confirmed, f"heard='{confirm_heard}'")

    if not confirmed:
        speak("Payment cancel कर दी गई।" if language == "hi" else "Payment cancelled.")
        return False

    # ── Step 7: Execute Payment ───────────────────────────────────────────
    _header("STEP 7", "Payment Execution")
    print(f"  {INFO} Sending ₹{parsed.amount} → {chosen.name} ({chosen.upi_id})")
    result = execute_payment(parsed.amount, chosen)

    _print_check(
        "Payment gateway",
        result.success,
        f"ref={result.reference_id}  msg={result.message}"
    )

    # ── Step 8: Log & Confirmation ────────────────────────────────────────
    _header("STEP 8", "Transaction Logging & Confirmation")
    log_transaction(
        result=result,
        speaker_similarity=similarity,
        voice_confidence=parsed.confidence,
        language=language,
        raw_command=raw_text,
    )

    print()
    print(f"  {INFO} Reference ID       : {result.reference_id}")
    print(f"  {INFO} Recipient          : {result.recipient.name}")
    print(f"  {INFO} Amount             : ₹{result.amount}")
    print(f"  {INFO} Speaker similarity : {similarity:.3f}")
    print(f"  {INFO} NLP confidence     : {parsed.confidence:.2f}")
    print(f"  {INFO} Language           : {language}")
    print()

    if result.success:
        print(f"  {GREEN}{BOLD}PAYMENT APPROVED ✓{RESET}")
        speak(result.hindi_summary() if language == "hi"
              else get_prompt("payment_thankyou", language))
    else:
        print(f"  {RED}{BOLD}PAYMENT FAILED ✗{RESET}")
        speak(get_prompt("auth_failed_cancelled", language))

    return True


def main() -> None:
    print(f"\n{BOLD}{'═'*52}{RESET}")
    print(f"{BOLD}   VOICEPAY — Hinglish Voice Payment System{RESET}")
    print(f"{BOLD}{'═'*52}{RESET}")
    print(f"  {DIM}Security: Liveness → Tone → Voiceprint → Phrase OTP → Confirm{RESET}")

    language = select_language()
    print(f"\n  {INFO} Language: {'Hindi' if language == 'hi' else 'English'}")
    speak(get_prompt("welcome", language))
    print_transaction_history(3)

    while True:
        try:
            run_transaction(language)
        except KeyboardInterrupt:
            break
        except Exception as e:
            print(f"\n  {FAIL} Unexpected error: {e}")
            speak("एक error आई। कृपया दोबारा try करें।" if language == "hi"
                  else "An error occurred. Please try again.")

        speak("अगली payment के लिए next कहिए, बंद करने के लिए exit कहिए।"
              if language == "hi"
              else "Say 'next' for another payment, or 'exit' to quit.")

        next_path = AUDIO_DIR / "next_command.wav"
        record_audio(duration_seconds=3, output_path=next_path)
        next_text = transcribe_command(next_path, language=language)
        print(f"\n  {INFO} Heard: '{next_text}'")

        # Hindi mode: Whisper outputs exit words in Devanagari or romanized
        exit_words = ["exit", "quit", "band", "stop", "nahi", "nahin",
                      "बंद", "रुको", "बस", "नहीं", "एग्जिट", "ख़त्म", "khatam", "bas"]
        if any(w in next_text.lower() for w in exit_words):
            speak("VoicePay इस्तेमाल करने के लिए शुक्रिया।" if language == "hi"
                  else "Thank you for using VoicePay.")
            break


if __name__ == "__main__":
    main()