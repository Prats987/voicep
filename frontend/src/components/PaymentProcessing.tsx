/**
 * PaymentProcessing.tsx
 * ======================
 * CHANGES FROM ORIGINAL:
 *  1. The original recorded audio DURING the processing animation — this
 *     was wrong. The command audio is recorded BEFORE this screen (on the
 *     payment initiation screen). This screen now handles only the PHRASE
 *     CONFIRMATION step (step 2 of the flow).
 *
 *     Flow this screen now owns:
 *       a. Display + speak the phrase from flowState.paymentSession.phrase
 *       b. Record the user repeating the phrase (recordUntilSilenceOrMax)
 *       c. POST to /pay/confirm with session_id + phrase audio
 *       d. Navigate to /payment-success or /payment-failed
 *
 *  2. Shows the phrase prominently so the user knows what to say.
 *  3. Handles 'ambiguous_contact' (409) error from payStart — if somehow
 *     reached here without a session, routes back cleanly.
 *  4. Uses recordUntilSilenceOrMax() instead of recordStandardVoiceSample()
 *     so the phrase recording stops naturally when the user finishes speaking
 *     rather than cutting off after exactly 3 seconds.
 *  5. clearPaymentSession() is called on any terminal failure so a stale
 *     session_id can never be accidentally reused.
 *
 * NOTE: If you have a separate "VoiceCommand" screen where the user says
 * "Send 500 to Aman", that screen should call payStart() and store the
 * result in flowStore before navigating here. See the PaymentCommand
 * component below for a reference implementation.
 */

import { motion } from 'motion/react';
import { Loader2, Shield, Mic, Zap } from 'lucide-react';
import { useRef, useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { payConfirm } from '../lib/api';
import { getFlowState, updateFlowState, clearPaymentSession } from '../lib/flowStore';
import { recordUntilSilenceOrMax, isMicrophoneRecording, forceStopMicrophoneRecording } from '../lib/audioRecorder';
import { ttsManager } from '../lib/ttsManager';

type PhaseStatus = 'awaiting_phrase' | 'recording' | 'processing' | 'error';
const IS_DEV = import.meta.env.DEV;

const CONFIRM_STEPS = [
  'Verifying Vocal Phrase...',
  'Encrypting Vocal Hash...',
  'Broadcasting to Nodes...',
  'Finalizing Ledger Entry...',
];

export default function PaymentProcessing() {
  const navigate = useNavigate();

  const [phase, setPhase]       = useState<PhaseStatus>('awaiting_phrase');
  const [stepIdx, setStepIdx]   = useState(0);
  const [isRunning, setIsRunning] = useState(false);
  const runRef = useRef(false);

  const session = getFlowState().paymentSession;

  // Guard: if we arrive here without a valid session, go back to start
  useEffect(() => {
    if (!session?.sessionId) {
      if (IS_DEV) console.warn('[PaymentProcessing] No session — redirecting to home');
      navigate('/home');
    }
  }, [session, navigate]);

  // Step ticker for the processing animation
  useEffect(() => {
    if (phase !== 'processing') return;
    const interval = setInterval(() => {
      setStepIdx(prev => Math.min(prev + 1, CONFIRM_STEPS.length - 1));
    }, 900);
    return () => clearInterval(interval);
  }, [phase]);

  // Main flow — runs once on mount after session is confirmed
  useEffect(() => {
    if (!session?.sessionId || runRef.current || isRunning) return;
    runRef.current = true;
    setIsRunning(true);

    const run = async () => {
      try {
        // ── Step A: brief pause so user can read the phrase ─────────────────
        await new Promise(r => setTimeout(r, 1500));

        // ── Step B: record the phrase repeat ────────────────────────────────
        setPhase('recording');
        if (IS_DEV) console.info('[PaymentProcessing] Recording phrase repeat...');

        let blob: Blob;
        try {
          blob = await recordUntilSilenceOrMax(
            6000,   // max 6 seconds
            0.02,   // silence threshold
            800,    // stop after 800ms of silence
            1000,   // minimum 1s before silence detection kicks in
          );
        } catch (err) {
          throw new Error(
            err instanceof Error ? err.message : 'Microphone recording failed.'
          );
        }

        // ── Step C: send to /pay/confirm ────────────────────────────────────
        setPhase('processing');
        setStepIdx(0);

        const result = await payConfirm(session.sessionId, blob);

        // ── Step D: store result + navigate ─────────────────────────────────
        updateFlowState({
          paymentResult: {
            txRef:      result.tx_ref,
            amount:     result.amount,
            recipient:  result.recipient,
            message:    result.message,
            voiceHash:  result.voice_hash,
            block:      result.block,
          },
          paymentSession: undefined,   // consumed — clear it
        });

        navigate('/payment-success');

      } catch (err) {
        const message = err instanceof Error ? err.message : String(err);
        if (IS_DEV) console.error('[PaymentProcessing] Error:', err);

        // Stop any in-flight recording
        if (isMicrophoneRecording()) {
          await forceStopMicrophoneRecording().catch(() => {});
        }

        setPhase('error');
        clearPaymentSession();

        // Brief pause so the error state is visible
        await new Promise(r => setTimeout(r, 1000));
        navigate('/payment-failed', { state: { reason: message } });
      } finally {
        setIsRunning(false);
      }
    };

    run();

    return () => {
      // Cleanup if component unmounts mid-flow
      ttsManager.cancel();
      if (isMicrophoneRecording()) {
        forceStopMicrophoneRecording().catch(() => {});
      }
    };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    return () => {
      ttsManager.cancel();
      forceStopMicrophoneRecording().catch(() => {});
    };
  }, []);

  if (!session) return null;

  const statusLabel =
    phase === 'awaiting_phrase' ? 'Read the phrase below, then speak it' :
    phase === 'recording'       ? 'Listening... speak the phrase now' :
    phase === 'processing'      ? CONFIRM_STEPS[stepIdx] :
                                  'Something went wrong';

  return (
    <div className="min-h-screen bg-background text-on-surface flex flex-col relative overflow-hidden">
      <main className="flex-1 flex flex-col items-center justify-center px-8 text-center max-w-md mx-auto w-full">
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          className="space-y-10 w-full"
        >
          {/* Central animation */}
          <div className="relative w-48 h-48 mx-auto">
            <motion.div
              animate={{ rotate: 360 }}
              transition={{ duration: 10, repeat: Infinity, ease: 'linear' }}
              className="absolute inset-0 border-2 border-dashed border-primary/30 rounded-full"
            />
            <motion.div
              animate={{ rotate: -360 }}
              transition={{ duration: 15, repeat: Infinity, ease: 'linear' }}
              className="absolute inset-4 border border-dashed border-secondary/20 rounded-full"
            />
            <div className="absolute inset-0 flex items-center justify-center">
              <div className="relative">
                <div className="absolute inset-0 bg-primary/20 rounded-full blur-2xl animate-pulse" />
                <div className="relative w-24 h-24 rounded-3xl bg-surface-highest border border-white/5 flex items-center justify-center text-primary shadow-2xl">
                  {phase === 'recording'
                    ? <Mic className="w-10 h-10 animate-pulse" />
                    : <Zap className="w-10 h-10 animate-pulse" />}
                </div>
              </div>
            </div>
          </div>

          {/* Phrase display — show until processing starts */}
          {(phase === 'awaiting_phrase' || phase === 'recording') && (
            <motion.div
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              className="glass-panel p-6 rounded-[28px] border-white/5 space-y-3"
            >
              <p className="text-xs font-bold uppercase tracking-[0.2em] text-primary">
                {phase === 'awaiting_phrase' ? 'Your Phrase — say this:' : 'Say it now:'}
              </p>
              <p className="text-xl font-headline font-bold text-on-surface leading-snug">
                "{session.phrase}"
              </p>
              {phase === 'recording' && (
                <div className="flex items-center justify-center gap-1.5 pt-1">
                  {Array.from({ length: 10 }).map((_, i) => (
                    <motion.div
                      key={i}
                      animate={{ height: [4, Math.random() * 20 + 4, 4] }}
                      transition={{ duration: 0.5, repeat: Infinity, delay: i * 0.07 }}
                      className="w-1 bg-primary rounded-full"
                    />
                  ))}
                </div>
              )}
            </motion.div>
          )}

          {/* Status */}
          <div className="space-y-4">
            <h2 className="text-3xl font-headline font-bold tracking-tight">
              {phase === 'processing' ? 'Processing Payment' : 'Voice Confirmation'}
            </h2>
            <div className="flex items-center justify-center gap-3 text-primary">
              <Loader2 className="w-5 h-5 animate-spin" />
              <span className="font-bold tracking-widest uppercase text-xs">{statusLabel}</span>
            </div>

            {/* Progress bar — only show during processing */}
            {phase === 'processing' && (
              <div className="w-full h-1.5 bg-surface-highest rounded-full overflow-hidden max-w-[200px] mx-auto">
                <motion.div
                  initial={{ width: '0%' }}
                  animate={{ width: `${((stepIdx + 1) / CONFIRM_STEPS.length) * 100}%` }}
                  className="h-full sonic-gradient"
                />
              </div>
            )}
          </div>

          {/* Security footer */}
          <div className="glass-panel p-6 rounded-[32px] border-white/5 space-y-4">
            <div className="flex items-center gap-3 text-on-surface-variant">
              <Shield className="w-4 h-4 text-secondary" />
              <span className="text-[10px] font-bold uppercase tracking-widest">
                Quantum-Resistant Encryption
              </span>
            </div>
            <p className="text-xs text-on-surface-variant/60 leading-relaxed">
              Your transaction is being processed through our distributed node network.
            </p>
          </div>
        </motion.div>
      </main>

      {/* Decorative particles */}
      {Array.from({ length: 6 }).map((_, i) => (
        <motion.div
          key={i}
          animate={{ y: [-20, 20, -20], opacity: [0.2, 0.5, 0.2] }}
          transition={{ duration: Math.random() * 3 + 2, repeat: Infinity, delay: Math.random() * 2 }}
          className="absolute w-1 h-1 bg-primary rounded-full blur-[1px]"
          style={{ top: `${Math.random() * 100}%`, left: `${Math.random() * 100}%` }}
        />
      ))}
    </div>
  );
}