from pathlib import Path

import config
from language_select import select_language
from record_audio import record_audio
from tts_engine import speak
from voice_prompts import get_prompt
from privacy_manager import (
    CONSENT_SCOPE_VOICE_AUTH,
    DEFAULT_CONSENT_VERSION,
    get_user_consent,
    log_consent,
)
from verify_speaker import extract_embedding, save_embedding


def main() -> None:
    base_dir = Path(__file__).resolve().parent
    audio_dir = base_dir / "audio"
    temp_wav_path = audio_dir / "enrolled_user.wav"
    encrypted_path = audio_dir / "enrolled_user.enc"

    audio_dir.mkdir(parents=True, exist_ok=True)

    # Step 0: Language selection
    language = select_language()

    user_id = input("Enter user ID for enrollment: ").strip()
    if not user_id:
        raise ValueError("User ID is required for enrollment.")

    if encrypted_path.exists():
        print(
            "Existing enrollment found. The speaker backend has moved to ECAPA-TDNN, "
            "so this voiceprint will be replaced."
        )

    consent = get_user_consent(user_id, scope=CONSENT_SCOPE_VOICE_AUTH)
    has_consent = bool(consent and consent.get("consent_given") is True)
    if not has_consent:
        print("Consent is required before enrollment.")
        print("Consent scope: voice authentication usage")
        answer = input("Do you consent to voice authentication usage? (yes/no): ").strip().lower()
        if answer not in {"y", "yes"}:
            print("Enrollment blocked: consent not provided.")
            return

        log_consent(
            user_id=user_id,
            consent_given=True,
            consent_version=DEFAULT_CONSENT_VERSION,
            scope=CONSENT_SCOPE_VOICE_AUTH,
            metadata={"source": "cli_enroll"},
        )

    print(f"VoicePay Enrollment for user: {user_id}")
    print("-------------------")
    speak(get_prompt("welcome_enrollment", language))

    if language == "hi":
        print('Please say clearly: "ऑथराइज़ वॉइसपे" (Authorize VoicePay)')
    else:
        print('Please say clearly: "Authorize VoicePay"')

    speak(get_prompt("say_authorize_voicepay", language))
    print(f"You will have {config.RECORD_SECONDS} seconds to speak.\n")
    speak(get_prompt("recording_start", language))

    record_audio(duration_seconds=config.RECORD_SECONDS, output_path=temp_wav_path)

    try:
        embedding = extract_embedding(temp_wav_path)
        save_embedding(embedding, encrypted_path)
    finally:
        # Never persist raw enrollment audio on disk.
        if temp_wav_path.exists():
            temp_wav_path.unlink()

    print("\nEnrollment complete.")
    speak(get_prompt("enrollment_complete", language))
    print(f"Encrypted embedding saved to: {encrypted_path}")
    print("If you enrolled before the ECAPA migration, please re-enroll all users.")


if __name__ == "__main__":
    main()