import { motion, AnimatePresence } from 'motion/react';
import { Mic, ArrowLeft, AlertTriangle } from 'lucide-react';
import { useState, useRef, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { payDialogStart, payDialogTurn } from '../lib/api';
import { getFlowState, updateFlowState, clearPaymentSession } from '../lib/flowStore';
import { recordUntilSilenceOrMax, isMicrophoneRecording, forceStopMicrophoneRecording } from '../lib/audioRecorder';
import { ttsManager } from '../lib/ttsManager';
import { voiceController } from '../lib/voiceController';

type ScreenPhase = 'initializing' | 'ready' | 'recording' | 'processing' | 'error';

export default function PaymentCommand() {
  console.log('[PaymentCommand] Component mounted!');
  const navigate = useNavigate();
  const runningRef = useRef(false);
  const initStartedRef = useRef(false);
  const langHint = (getFlowState().language === 'hi' ? 'hi' : 'en') as 'en' | 'hi';

  const [phase, setPhase] = useState<ScreenPhase>('initializing');
  const [error, setError] = useState('');
  const [prompt, setPrompt] = useState('Whom would you like to pay?');
  const [sessionId, setSessionId] = useState('');
  const isProcessing = phase === 'processing';

  // ── 1. Primitive callbacks (no dependencies on other callbacks) ──────────────

  const speakPromptStrict = useCallback(async (text: string, lang: 'en' | 'hi') => {
    if (!text) return;
    await voiceController.speak(text, lang);
  }, []);

  const playBeepStrict = useCallback(async () => {
    await voiceController.beep();
  }, []);

  // ── 2. handleError — must be defined before any useEffect or callback that uses it ──

  const handleError = useCallback((message: string) => {
    setError(message);
    setPhase('error');
    clearPaymentSession();
    if (isMicrophoneRecording()) {
      forceStopMicrophoneRecording().catch(() => {});
    }
  }, []);

  // ── 3. Init effect ────────────────────────────────────────────────────────────

  useEffect(() => {
    // Reset guards on each true mount (survives Strict Mode double-invoke)
    if (initStartedRef.current) return;
    initStartedRef.current = true;
    runningRef.current = false;

    voiceController.stopVoiceFlow();
    ttsManager.cancel();

    let mounted = true;
    initStartedRef.current = true;

    const init = async () => {
      try {
        const { userId } = getFlowState();
        console.log('[PaymentCommand.init] Starting with userId:', userId);
        const start = await payDialogStart(userId, langHint);
        console.log('[PaymentCommand.init] Got response:', start);
        if (!mounted) {
          console.log('[PaymentCommand.init] Component unmounted, ignoring');
          return;
        }
        setSessionId(start.session_id);
        setPrompt(start.message || 'Whom would you like to pay?');
        setPhase('ready');
        console.log('[PaymentCommand.init] Phase set to ready');
      } catch (err) {
        if (!mounted) return;
        const message = err instanceof Error ? err.message : 'Could not start payment. Please try again.';
        console.error('[PaymentCommand.init] Error:', message, err);
        setError(message);
        setPhase('error');
      }
    };

    init();

    return () => {
      mounted = false;
      initStartedRef.current = false;
    };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // ── 4. Cleanup on unmount ────────────────────────────────────────────────────

  useEffect(() => {
    return () => {
      ttsManager.cancel();
      forceStopMicrophoneRecording().catch(() => {});
    };
  }, []);

  // ── 5. startRecording — depends on handleError, speakPromptStrict, playBeepStrict ──

  const startRecording = useCallback(async () => {
    console.log('[startRecording] Called with:', { sessionId, running: runningRef.current, isProcessing });
    if (!sessionId || runningRef.current || isProcessing) {
      console.log('[startRecording] Early return - conditions not met');
      return;
    }

    const voiceState = voiceController.getState();
    console.log('[startRecording] Voice state:', voiceState);

    if (voiceState.isListening) {
      console.log('[startRecording] Stopping listening');
      voiceController.stopListening();
    }
    if (voiceState.isSpeaking) {
      console.log('[startRecording] Canceling speak');
      ttsManager.cancel();
      await new Promise((resolve) => window.setTimeout(resolve, 120));
    }

    runningRef.current = true;
    setError('');

    // Speak → delay → beep → record
    setPhase('processing');
    try {
      console.log('[startRecording] Speaking prompt:', prompt);
      await speakPromptStrict(prompt, langHint ?? 'en');
      console.log('[startRecording] Speech complete');
    } catch (err) {
      console.error('[startRecording] Speech error:', err);
      runningRef.current = false;
      handleError('Could not play prompt. Please retry.');
      return;
    }

    await new Promise((resolve) => window.setTimeout(resolve, 300));

    try {
      console.log('[startRecording] Playing beep');
      await playBeepStrict();
      console.log('[startRecording] Beep complete');
    } catch (err) {
      console.error('[startRecording] Beep error:', err);
      runningRef.current = false;
      handleError('Could not play beep. Please retry.');
      return;
    }

    setPhase('recording');

    let blob: Blob;
    try {
      console.log('[startRecording] Recording...');
      blob = await recordUntilSilenceOrMax(9000, 0.02, 1500, 3000);
      console.log('[startRecording] Recording complete');
    } catch (err) {
      console.error('[startRecording] Recording error:', err);
      runningRef.current = false;
      handleError(err instanceof Error ? err.message : 'Microphone error. Check permissions.');
      return;
    }

    setPhase('processing');

    try {
      console.log('[startRecording] Sending to dialog turn...');
      const step = await payDialogTurn(sessionId, blob, langHint);
      console.log('[startRecording] Dialog response:', step);
      console.log('[DEBUG] Dialog response JSON:', JSON.stringify(step, null, 2));
      setPrompt(step.prompt || prompt);

      if (step.state === 'completed' && step.success) {
        updateFlowState({
          paymentResult: {
            txRef: step.tx_ref || '',
            amount: step.amount || 0,
            recipient: step.recipient || '',
            message: step.prompt || 'Payment successful.',
          },
          paymentSession: undefined,
        });
        navigate('/payment-success');
        return;
      }

      if (step.state === 'cancelled') {
        clearPaymentSession();
        navigate('/payment-failed', { state: { reason: 'Payment cancelled.' } });
        return;
      }

      if (step.state === 'awaiting_phrase' && step.phrase) {
        setPrompt(`Please say: "${step.phrase}"`);
        setPhase('ready');
        return;
      }

      setPhase('ready');
    } catch (err) {
      console.error('[startRecording] Dialog turn error:', err);
      const message = err instanceof Error ? err.message : 'Payment step failed. Please try again.';
      handleError(message);
    } finally {
      runningRef.current = false;
    }
  }, [sessionId, langHint, prompt, isProcessing, navigate, handleError, speakPromptStrict, playBeepStrict]);

  // ── 6. Auto-trigger when phase becomes ready ─────────────────────────────────

  useEffect(() => {
    if (phase !== 'ready' || !sessionId || runningRef.current || isProcessing) return;

    let cancelled = false;
    console.log('[PaymentCommand] Phase ready - scheduling auto start');

    const timer = window.setTimeout(() => {
      if (cancelled || runningRef.current) return;
      console.log('[PaymentCommand] Auto-triggering startRecording');
      startRecording();
    }, 120);

    // Recovery retry in case first trigger was blocked by transient browser audio state
    // const retryTimer = window.setTimeout(() => {
    //   if (cancelled || runningRef.current) return;
    //   console.log('[PaymentCommand] Retry auto-triggering startRecording');
    //   startRecording();
    // }, 900);

    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [phase, sessionId, isProcessing, startRecording]);

  // ── 7. Retry handler ─────────────────────────────────────────────────────────

  const retry = async () => {
    runningRef.current = false;
    setError('');
    setPhase('initializing');
    initStartedRef.current = false;
    try {
      const { userId } = getFlowState();
      const start = await payDialogStart(userId, langHint);
      setSessionId(start.session_id);
      setPrompt(start.message || 'Whom would you like to pay?');
      setPhase('ready');
    } catch (err) {
      handleError(err instanceof Error ? err.message : 'Could not restart payment flow.');
    }
  };

  // ── 8. Render ────────────────────────────────────────────────────────────────

  return (
    <div className="min-h-screen bg-background text-on-surface flex flex-col relative overflow-hidden">
      <header className="flex items-center px-6 h-16 w-full fixed top-0 bg-background/80 backdrop-blur-md z-50">
        <button onClick={() => navigate(-1)} className="text-primary mr-4">
          <ArrowLeft className="w-6 h-6" />
        </button>
        <h1 className="text-xl font-bold tracking-tighter text-primary font-headline">Voice Payment</h1>
      </header>

      <main className="flex-1 flex flex-col items-center justify-center px-8 text-center max-w-md mx-auto w-full">
        <AnimatePresence mode="wait">
          {(phase === 'initializing' || phase === 'ready' || phase === 'recording' || phase === 'processing') && (
            <motion.div
              key="record"
              initial={{ opacity: 0, scale: 0.9 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0 }}
              className="space-y-12 w-full"
            >
              <div className="space-y-4">
                <h2 className="text-3xl font-headline font-bold tracking-tight">
                  {phase === 'processing' ? 'Processing...' : phase === 'recording' ? 'Listening...' : 'Voice Payment'}
                </h2>
                <p className="text-on-surface-variant text-sm">{prompt}</p>
              </div>

              <button
                onClick={startRecording}
                disabled={phase === 'recording' || phase === 'processing' || phase === 'initializing'}
                className={`w-36 h-36 rounded-full mx-auto flex items-center justify-center shadow-2xl transition-all
                  ${phase === 'recording'
                    ? 'bg-primary/20 border-2 border-primary cursor-default'
                    : 'sonic-gradient shadow-primary/30 active:scale-95'}`}
              >
                <motion.div
                  animate={phase === 'recording' ? { scale: [1, 1.15, 1] } : {}}
                  transition={{ duration: 1.2, repeat: Infinity }}
                >
                  <Mic className={`w-14 h-14 ${phase === 'recording' ? 'text-primary' : 'text-white'}`} />
                </motion.div>
              </button>
            </motion.div>
          )}

          {phase === 'error' && (
            <motion.div
              key="error"
              initial={{ opacity: 0, scale: 0.9 }}
              animate={{ opacity: 1, scale: 1 }}
              className="space-y-8 w-full"
            >
              <div className="w-24 h-24 rounded-full bg-error/10 mx-auto flex items-center justify-center border border-error/20">
                <AlertTriangle className="w-12 h-12 text-error" />
              </div>
              <div className="space-y-2">
                <h2 className="text-2xl font-headline font-bold">Something Went Wrong</h2>
                <p className="text-on-surface-variant text-sm">{error}</p>
              </div>
              <button
                onClick={retry}
                className="w-full h-14 sonic-gradient rounded-xl font-headline font-bold text-white text-base shadow-xl shadow-primary/20 active:scale-[0.98] transition-all"
              >
                Try Again
              </button>
            </motion.div>
          )}
        </AnimatePresence>
      </main>
    </div>
  );
}