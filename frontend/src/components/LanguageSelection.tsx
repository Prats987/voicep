import { motion } from 'motion/react';
import { ArrowLeft, Check, Globe } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { getFlowState, updateFlowState } from '../lib/flowStore';
import { normalizeVoiceLanguage, tVoice, type SupportedVoiceLanguage } from '../lib/tts';
import { useVoiceControllerState, voiceController } from '../lib/voiceController';
import { forceStopMicrophoneRecording } from '../lib/audioRecorder';
import { ttsManager } from '../lib/ttsManager';

const languages = [
  { name: 'English', native: 'English', code: 'en' },
  { name: 'Hindi', native: 'हिन्दी', code: 'hi' },
  { name: 'Tamil', native: 'தமிழ்', code: 'ta' },
  { name: 'Telugu', native: 'తెలుగు', code: 'te' },
  { name: 'Kannada', native: 'ಕನ್ನಡ', code: 'kn' },
  { name: 'Marathi', native: 'मराठी', code: 'mr' },
  { name: 'Bengali', native: 'বাংলা', code: 'bn' },
  { name: 'Gujarati', native: 'ગુજરાતી', code: 'gu' },
  { name: 'Malayalam', native: 'മലയാളം', code: 'ml' }
];

let lastLanguageSelectionRunAt = 0;

export default function LanguageSelection() {
  const navigate = useNavigate();
  const voice = useVoiceControllerState();
  const [selected, setSelected] = useState('en');
  const [isProcessing, setIsProcessing] = useState(false);
  const [error, setError] = useState('');
  const startedRef = useRef(false);

  const setVoiceState = (next: 'language_selection' | 'error') => {
    console.log('[STATE]', next);
  };

  const ENGLISH_KEYWORDS = ['english', 'eng'];
  const HINDI_KEYWORDS = ['hindi', 'हिंदी'];

  const detectLanguage = (transcript: string): SupportedVoiceLanguage => {
    const normalized = transcript.toLowerCase();
    const hasEnglish = ENGLISH_KEYWORDS.some((keyword) => normalized.includes(keyword.toLowerCase()));
    if (hasEnglish) return 'en';

    const hasHindi = HINDI_KEYWORDS.some(
      (keyword) => normalized.includes(keyword.toLowerCase()) || transcript.includes(keyword),
    );
    if (hasHindi) return 'hi';

    return 'en';
  };

  // Only listens — beep + timing is handled by the caller
  const listenWithRetry = async (): Promise<string> => {
    const maxRetries = 2;
    for (let attempt = 0; attempt <= maxRetries; attempt += 1) {
      const transcript = await voiceController.startListening({ lang: 'en-IN', timeoutMs: 5000 });
      console.log('[VOICE INPUT]', transcript);

      if (transcript.trim()) {
        return transcript;
      }

      if (attempt < maxRetries) {
        // Speak retry prompt, pause, beep, then loop back to listen
        await voiceController.speak("I didn't hear anything, please try again", 'en');
        await new Promise((resolve) => setTimeout(resolve, 600));
        await voiceController.beep();
        await new Promise((resolve) => setTimeout(resolve, 400));
      }
    }

    throw new Error('No voice input detected after retries.');
  };

  useEffect(() => {
    const runVoiceSelection = async () => {
      if (startedRef.current) return;

      const now = Date.now();
      if (now - lastLanguageSelectionRunAt < 1500) return;
      lastLanguageSelectionRunAt = now;

      startedRef.current = true;

      if (!voiceController.startVoiceFlow('language_selection')) {
        return;
      }

      setIsProcessing(true);
      setError('');

      try {
        const initialLang = normalizeVoiceLanguage(getFlowState().language);
        setVoiceState('language_selection');
        console.log('[LANG]', initialLang);

        // 1. Speak the prompt — fully awaited
        await voiceController.speak(tVoice('chooseLang', initialLang), initialLang);

        // 2. Gap after TTS to let audio tail clear
        await new Promise((resolve) => setTimeout(resolve, 600));

        // 3. Beep to signal "speak now"
        await voiceController.beep();

        // 4. Short gap after beep before mic opens
        await new Promise((resolve) => setTimeout(resolve, 400));

        // 5. Listen (with internal retry that also follows speak→gap→beep→gap pattern)
        const transcript = await listenWithRetry();

        const detected = detectLanguage(transcript);
        setSelected(detected);
        updateFlowState({ language: detected });
        console.log('[LANG]', detected);

        if (!transcript.trim()) {
          await voiceController.speak(tVoice('languageFallback', 'en'), 'en');
        } else {
          await voiceController.speak(
            detected === 'hi' ? tVoice('languageSetHi', 'hi') : tVoice('languageSetEn', 'en'),
            detected,
          );
        }

        navigate('/voice-enrollment');
      } catch (err) {
        setVoiceState('error');
        setError(err instanceof Error ? err.message : 'Voice language selection failed.');
      } finally {
        voiceController.stopVoiceFlow('language_selection');
        setIsProcessing(false);
      }
    };

    runVoiceSelection();

    return () => {
      voiceController.stopVoiceFlow('language_selection');
      ttsManager.cancel();
      forceStopMicrophoneRecording().catch(() => {});
    };
  }, [navigate]); // removed isProcessing — it caused re-runs on state change

  const normalizeUiSelection = (code: string): SupportedVoiceLanguage => {
    return code === 'hi' ? 'hi' : 'en';
  };

  return (
    <div className="min-h-screen bg-background text-on-surface flex flex-col relative overflow-hidden">
      <header className="flex items-center px-6 h-16 w-full fixed top-0 bg-background/80 backdrop-blur-md z-50">
        <button 
          onClick={() => navigate('/consent')}
          className="text-primary mr-4"
        >
          <ArrowLeft className="w-6 h-6" />
        </button>
        <h1 className="text-xl font-bold tracking-tighter text-primary font-headline">Select Language</h1>
      </header>

      <main className="flex-1 flex flex-col px-6 pt-24 pb-12 max-w-md mx-auto w-full">
        <motion.div 
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          className="space-y-8"
        >
          <div className="space-y-2">
            <h2 className="text-3xl font-headline font-bold tracking-tight">Preferred Language</h2>
            <p className="text-on-surface-variant">Choose the language you'll use for voice commands and payments.</p>
          </div>

          <div className="grid grid-cols-2 gap-4">
            {languages.map((lang, i) => (
              <motion.button
                key={lang.code}
                initial={{ opacity: 0, scale: 0.9 }}
                animate={{ opacity: 1, scale: 1 }}
                transition={{ delay: i * 0.05 }}
                onClick={() => setSelected(lang.code)}
                className={`relative p-5 rounded-2xl border transition-all duration-300 text-left flex flex-col justify-between h-32 ${
                  selected === lang.code 
                    ? 'bg-primary/10 border-primary shadow-lg shadow-primary/10' 
                    : 'bg-surface-low border-white/5 hover:bg-surface-high'
                }`}
              >
                {selected === lang.code && (
                  <div className="absolute top-3 right-3 w-6 h-6 rounded-full bg-primary flex items-center justify-center">
                    <Check className="w-4 h-4 text-white" />
                  </div>
                )}
                <span className={`text-xs font-bold uppercase tracking-widest ${selected === lang.code ? 'text-primary' : 'text-on-surface-variant'}`}>
                  {lang.name}
                </span>
                <span className={`text-2xl font-headline font-bold ${selected === lang.code ? 'text-on-surface' : 'text-on-surface-variant'}`}>
                  {lang.native}
                </span>
              </motion.button>
            ))}
          </div>

          <div className="pt-4">
            <button 
              onClick={() => {
                const language = normalizeUiSelection(selected);
                updateFlowState({ language });
                console.log('[LANG]', language);
                navigate('/voice-enrollment');
              }}
              disabled={isProcessing || voice.isSpeaking || voice.isListening}
              className="w-full h-16 sonic-gradient rounded-xl font-headline font-bold text-white text-lg shadow-xl shadow-primary/20 active:scale-[0.98] transition-all flex items-center justify-center gap-3"
            >
              Continue
              <Globe className="w-5 h-5" />
            </button>
            {error && <p className="mt-3 text-xs text-error">{error}</p>}
          </div>
        </motion.div>
      </main>

      {/* Decorative Background */}
      <div className="fixed top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-full h-full opacity-[0.03] pointer-events-none -z-10">
        <Globe className="w-full h-full" />
      </div>
    </div>
  );
}