import { voiceController } from './voiceController';

export type SupportedVoiceLanguage = 'en' | 'hi';

export const voiceTranslations = {
  en: {
    welcome: 'Welcome to VoicePay. We will authorize your voice.',
    chooseLang: 'Choose language',
    authComplete: 'Authorization completed successfully.',
    enrollmentInstruction: "Please say Authorize VoicePay three times after the beep.",
    samplePrompt: 'Sample {index}. Please speak after the beep.',
    enrollmentSuccess: 'Voice enrollment completed successfully.',
    enrollmentError: 'Voice enrollment failed. Please try again.',
    languageSetEn: 'English selected.',
    languageSetHi: 'Hindi selected.',
    languageFallback: 'I did not catch that. Defaulting to English.',
  },
  hi: {
    welcome: 'वॉइसपे में आपका स्वागत है। हम आपकी आवाज़ सत्यापित करेंगे।',
    chooseLang: 'अपनी भाषा चुनें। अंग्रेज़ी या हिंदी बोलें।',
    authComplete: 'प्रमाणीकरण सफलतापूर्वक पूरा हुआ।',
    enrollmentInstruction: "बीप के बाद 'Authorize VoicePay' तीन बार बोलें।",
    samplePrompt: 'नमूना {index}. बीप के बाद बोलें।',
    enrollmentSuccess: 'वॉइस नामांकन सफल रहा।',
    enrollmentError: 'वॉइस नामांकन असफल रहा। कृपया दोबारा प्रयास करें।',
    languageSetEn: 'अंग्रेज़ी चुनी गई है।',
    languageSetHi: 'हिंदी चुनी गई है।',
    languageFallback: 'मैं समझ नहीं पाया। डिफॉल्ट अंग्रेज़ी चुनी गई है।',
  },
} as const;

export type VoiceTranslationKey = keyof (typeof voiceTranslations)['en'];

export function normalizeVoiceLanguage(lang?: string): SupportedVoiceLanguage {
  return lang === 'hi' ? 'hi' : 'en';
}

export function tVoice(key: VoiceTranslationKey, lang: SupportedVoiceLanguage, vars?: Record<string, string | number>): string {
  const dictionary = voiceTranslations[lang] || voiceTranslations.en;
  let text: string = dictionary[key] || voiceTranslations.en[key];
  if (!vars) return text;
  Object.entries(vars).forEach(([k, v]) => {
    text = text.replaceAll(`{${k}}`, String(v));
  });
  return text;
}

export function speak(text: string, lang: SupportedVoiceLanguage = 'en'): Promise<void> {
  return voiceController.speak(text, lang);
}

export function cancelSpeak(): void {
  voiceController.cancelSpeak();
}

export async function playBeep(durationMs = 180, frequency = 880): Promise<void> {
  await voiceController.beep(durationMs, frequency);
}
