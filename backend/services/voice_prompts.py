"""
voice_prompts.py — Localized TTS Prompts

All Hindi prompts use proper Devanagari script.
Verb forms use feminine conjugation to match gTTS Hindi female voice.
"""

PROMPTS = {
    "ask_payee": {
        "en": "Whom would you like to pay?",
        "hi": "आप किसे भुगतान करना चाहेंगे?",
    },
    "ask_amount": {
        "en": "How much would you like to pay?",
        "hi": "आप कितनी राशि का भुगतान करना चाहेंगे?",
    },
    "contact_conflict": {
        "en": "Multiple contacts found: {names}. Whom would you like to pay?",
        "hi": "कई संपर्क मिले: {names}। आप किसे भुगतान करना चाहेंगे?",
    },
    "confirm_payment": {
        "en": "Paying {amount} to {name}. Is this correct? Yes or no.",
        "hi": "{name} को {amount} रुपये भेज रहे हैं। क्या यह सही है? हाँ या नहीं।",
    },
    "payment_success": {
        "en": "Payment successful! Thank you for using VoicePay.",
        "hi": "भुगतान सफल! VoicePay उपयोग करने के लिए धन्यवाद।",
    },
    "say_wake_word": {
        "en": "Please say 'Hey VoicePay' to begin payment.",
        "hi": "कृपया 'हे वॉइसपे' कहें ताकि भुगतान शुरू हो सके।",
    },
    "listening_for_command": {
        "en": "Listening for your payment command.",
        "hi": "आपका भुगतान कमांड सुना जा रहा है।",
    },
    "say_wake_word_again": {
        "en": "Say 'Hey VoicePay' to continue.",
        "hi": "आगे बढ़ने के लिए 'हे वॉइसपे' कहें।",
    },
    "welcome": {
        "en": "Welcome to VoicePay. Your voice is your password.",
        "hi": "VoicePay में आपका स्वागत है। आपकी आवाज़ ही आपका पासवर्ड है।",
    },
    "say_command": {
        "en": "Please say your payment command. For example: Send five hundred rupees to Aman.",
        "hi": "कृपया अपना payment command बोलिए। जैसे: अमन को पाँच सौ रुपये भेजो।",
    },
    "clarify_contact": {
        "en": "Which Aman do you mean? Please say the full name.",
        "hi": "कौन सा अमन? कृपया पूरा नाम बोलिए।",
    },
    "confirm_phrase_intro": {
        "en": "Now repeat the confirmation phrase.",
        "hi": "अब confirmation phrase दोहराइए।",
    },
    "recording_start": {
        "en": "Recording now. Please speak.",
        "hi": "Recording शुरू हो रही है। कृपया बोलिए।",
    },
    "processing": {
        "en": "Processing your voice. Please wait.",
        "hi": "आपकी आवाज़ process हो रही है। कृपया प्रतीक्षा करें।",
    },
    "verified": {
        "en": "Voice verified successfully.",
        "hi": "आवाज़ verify हो गई।",
    },
    "voice_auth_failed_retry": {
        "en": "Voice did not match. Authentication failed.",
        "hi": "आवाज़ मेल नहीं खाई। Authentication सफल नहीं हुई।",
    },
    "payment_thankyou": {
        "en": "Payment successful. Thank you for using VoicePay.",
        "hi": "Payment सफल रही। VoicePay इस्तेमाल करने के लिए शुक्रिया।",
    },
    "auth_failed_cancelled": {
        "en": "Authentication failed. Transaction has been cancelled.",
        "hi": "Authentication सफल नहीं हुई। Transaction cancel कर दिया गया है।",
    },
    "welcome_enrollment": {
        "en": "Welcome to VoicePay enrollment. We will now record your voice. Please speak clearly.",
        "hi": "VoicePay Enrollment में आपका स्वागत है। अब आपकी आवाज़ रिकॉर्ड की जाएगी। कृपया स्पष्ट रूप से बोलिए।",
    },
    "say_authorize_voicepay": {
        "en": "Please say 'Authorize VoicePay'.",
        "hi": "कृपया कहिए 'ऑथराइज़ वॉइसपे'।",
    },
    "enrollment_complete": {
        "en": "Enrollment complete.",
        "hi": "Enrollment पूरी हो गई।",
    },
    "language_ask": {
        "en": "Please say English or Hindi to select your language.",
        "hi": "कृपया English या Hindi बोलिए।",
    },
}


def get_prompt(key: str, language: str) -> str:
    """
    Return the prompt string for the given key and language.
    Falls back to English if Hindi prompt not defined.
    """
    entry = PROMPTS.get(key)
    if not entry:
        return f"[missing prompt: {key}]"
    return entry.get(language) or entry.get("en") or f"[missing prompt: {key}/{language}]"