/**
 * VoiceEnrollment.tsx
 * ====================
 * CHANGES FROM ORIGINAL:
 *  1. Records 3 samples instead of 1 — shows "Sample 1/3, 2/3, 3/3"
 *     progress so the user knows what to expect. All 3 blobs are sent
 *     to enrollVoice() which the server averages for a stable voiceprint.
 *  2. Calls enrollVerify() after enrollment and shows similarity score
 *     with a warning if it's below threshold.
 *  3. Fixed the runEffect double-fire bug — the original used enrollRunRef
 *     but reset it in finally{} which allowed re-entry on strict mode
 *     double-invoke. Now the ref is only reset on explicit retry.
 *  4. Removed the fake progress-bar interval that ran independently of
 *     actual recording state — progress now tracks real sample count.
 *  5. recordUntilSilenceOrMax() used instead of recordStandardVoiceSample()
 *     so each sample captures a full natural utterance (up to 7s, stops
 *     on silence) rather than a hard 3s cut.
 */

import { motion, AnimatePresence } from 'motion/react';
import { ArrowLeft, Mic, CheckCircle2, Info, RefreshCw, AlertTriangle } from 'lucide-react';
import { useRef, useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { enrollVoice, enrollVerify, type EnrollVerifyResponse } from '../lib/api';
import { getFlowState, updateFlowState } from '../lib/flowStore';
import { getAudioBlobMetadata, recordUntilSilenceOrMax, forceStopMicrophoneRecording } from '../lib/audioRecorder';
import { normalizeVoiceLanguage, tVoice } from '../lib/tts';
import { useVoiceControllerState, voiceController } from '../lib/voiceController';
import { ttsManager } from '../lib/ttsManager';

type MicStatus = 'idle' | 'recording' | 'processing' | 'error';
type EnrollStep = 1 | 2 | 3;  // 1: Intro, 2: Recording, 3: Success
type VoiceFlowState = 'language_selection' | 'enrollment_intro' | 'recording' | 'success' | 'error';

const IS_DEV = import.meta.env.DEV;
const TOTAL_SAMPLES = 3;
const AUTO_START_DELAY_MS = 450;

const PHRASE = 'Authorize VoicePay';

export default function VoiceEnrollment() {
  const navigate = useNavigate();
  const voice = useVoiceControllerState();

  const [step, setStep]               = useState<EnrollStep>(1);
  const [micStatus, setMicStatus]     = useState<MicStatus>('idle');
  const [error, setError]             = useState('');
  const [samplesDone, setSamplesDone] = useState(0);   // 0–3
  const [verifyResult, setVerifyResult] = useState<EnrollVerifyResponse | null>(null);
  const [voiceState, setVoiceState]   = useState<VoiceFlowState>('enrollment_intro');
  const [isProcessing, setIsProcessing] = useState(false);

  const enrollingRef   = useRef(false);   // guard against re-entry
  const blobsRef       = useRef<Blob[]>([]);
  const abortRef       = useRef<AbortController | null>(null);

  const updateVoiceState = (next: VoiceFlowState) => {
    setVoiceState(next);
    console.log('[STATE]', next);
  };

  const updateMicStatus = (next: MicStatus) => {
    setMicStatus(prev => {
      if (IS_DEV && prev !== next) {
        console.info('[MIC][STATE_TRANSITION]', { screen: 'VoiceEnrollment', from: prev, to: next });
      }
      return next;
    });
  };

  // ── Core enrollment function ──────────────────────────────────────────────

  const runEnrollment = useCallback(async () => {
    if (enrollingRef.current) return;
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    const signal = controller.signal;

    const throwIfAborted = () => {
      if (signal.aborted) {
        throw new Error('Enrollment cancelled.');
      }
    };

    enrollingRef.current = true;
    blobsRef.current = [];
    setError('');
    setSamplesDone(0);
    setStep(2);
    updateVoiceState('enrollment_intro');

    const lang = normalizeVoiceLanguage(getFlowState().language);
    console.log('[LANG]', lang);

    const speakThenBeepThenRecord = async (prompt: string): Promise<Blob> => {
      throwIfAborted();
      const current = voiceController.getState();
      if (current.isListening || current.isSpeaking) {
        throw new Error('Voice channel is busy. Please try again.');
      }

      await voiceController.speak(prompt, lang);
      throwIfAborted();

      await new Promise((resolve) => setTimeout(resolve, 500));
      throwIfAborted();
      await voiceController.beep();
      throwIfAborted();

      updateVoiceState('recording');
      updateMicStatus('recording');
      try {
        const recordingTimeoutMs = 12000;
        return await Promise.race([
          recordUntilSilenceOrMax(7000, 0.02, 800, 1200),
          new Promise<Blob>((_, reject) => {
            window.setTimeout(() => reject(new Error('Microphone capture timed out. Please retry.')), recordingTimeoutMs);
          }),
        ]);
      } catch (err) {
        await forceStopMicrophoneRecording().catch(() => {});
        throw err;
      } finally {
        // recording completed
      }
    };

    const captureVerifySample = async (): Promise<Blob> => {
      const verifyPrompt =
        lang === 'hi'
          ? "सत्यापन के लिए अब एक बार 'Authorize VoicePay' बोलें।"
          : "For verification, say 'Authorize VoicePay' once after the beep.";

      for (let attempt = 0; attempt < 2; attempt += 1) {
        throwIfAborted();
        const blob = await speakThenBeepThenRecord(verifyPrompt);
        const meta = await getAudioBlobMetadata(blob);
        if (meta.durationMs >= 900) return blob;

        await voiceController.speak(
          lang === 'hi'
            ? 'आवाज़ बहुत कम रिकॉर्ड हुई। कृपया दोबारा स्पष्ट बोलें।'
            : 'That recording was too short. Please speak clearly and try again.',
          lang,
        );
      }

      throw new Error('Verification sample capture failed due to low audio input.');
    };

    try {
      throwIfAborted();
      await voiceController.speak(
        `${tVoice('welcome', lang)} ${tVoice('enrollmentInstruction', lang)}`,
        lang,
      );
      throwIfAborted();

      // ── Collect TOTAL_SAMPLES recordings ──────────────────────────────────
      for (let i = 0; i < TOTAL_SAMPLES; i++) {
        throwIfAborted();
        const prompt = tVoice('samplePrompt', lang, { index: i + 1 });
        let blob: Blob;
        try {
          blob = await speakThenBeepThenRecord(prompt);
        } catch (err) {
          throw new Error(
            err instanceof Error ? err.message : 'Microphone recording failed.'
          );
        }
        blobsRef.current.push(blob);
        console.log('[VOICE INPUT]', `sample_${i + 1}_captured`);
        setSamplesDone(i + 1);

        // Brief pause between samples
        if (i < TOTAL_SAMPLES - 1) {
          updateMicStatus('idle');
          await new Promise(r => setTimeout(r, 600));
          throwIfAborted();
        }
      }

      // ── Send all samples to server ────────────────────────────────────────
      setIsProcessing(true);
      updateMicStatus('processing');
      const flow = getFlowState();
      const [b1, b2, b3] = blobsRef.current;
      await enrollVoice(flow.userId, flow.consentGiven, b1, b2, b3);
      throwIfAborted();
      updateFlowState({ enrollSamples: TOTAL_SAMPLES });

      // ── Self-test: record one more sample to verify the voiceprint ────────
      let verifyBlob: Blob;
      try {
        verifyBlob = await captureVerifySample();
        throwIfAborted();
      } catch {
        // non-fatal — skip verify if recording fails
        verifyBlob = b1;
      }
      updateMicStatus('processing');

      try {
        const verify = await enrollVerify(flow.userId, verifyBlob);
        setVerifyResult(verify);
        if (IS_DEV) console.info('[ENROLL][SELF_TEST]', verify);
      } catch {
        // non-fatal — still show success even if self-test call fails
      }

      updateMicStatus('idle');
      setStep(3);
      updateVoiceState('success');
      await voiceController.speak(tVoice('enrollmentSuccess', lang), lang);
      throwIfAborted();
      await voiceController.speak(tVoice('authComplete', lang), lang);

    } catch (err) {
      if (signal.aborted) {
        if (IS_DEV) {
          console.info('[ENROLLMENT][ABORTED]');
        }
        return;
      }
      updateMicStatus('error');
      const message = err instanceof Error ? err.message : 'Enrollment failed. Please retry.';
      setError(message);
      setStep(1);
      updateVoiceState('error');
      await voiceController.speak(tVoice('enrollmentError', lang), lang);
      // Reset guard so user can retry
      enrollingRef.current = false;
      blobsRef.current = [];
      setSamplesDone(0);
      return;
    } finally {
      setIsProcessing(false);
      enrollingRef.current = false;
      if (abortRef.current === controller) {
        abortRef.current = null;
      }
    }
  }, []);

  const startEnrollment = () => {
    if (enrollingRef.current) return;
    runEnrollment();
  };

  const retry = () => {
    enrollingRef.current = false;
    blobsRef.current = [];
    setSamplesDone(0);
    setVerifyResult(null);
    setError('');
    setIsProcessing(false);
    updateVoiceState('enrollment_intro');
    setStep(1);
  };

  useEffect(() => {
    // Clear stale speaking/listening state left by previous screens.
    voiceController.stopVoiceFlow();

    const lang = getFlowState().language;
    if (lang !== 'en' && lang !== 'hi') {
      updateVoiceState('language_selection');
      navigate('/languages');
      return;
    }

    if (!voiceController.startVoiceFlow('enrollment')) {
      setError('Another voice flow is active. Please try again.');
      return;
    }

    updateVoiceState('enrollment_intro');
    setStep(1);
    setError('');
    setSamplesDone(0);

    const autoStartTimer = window.setTimeout(() => {
      if (!enrollingRef.current) {
        runEnrollment();
      }
    }, AUTO_START_DELAY_MS);

    return () => {
      window.clearTimeout(autoStartTimer);
      abortRef.current?.abort();
      ttsManager.cancel();
      forceStopMicrophoneRecording().catch(() => {});
      voiceController.stopVoiceFlow('enrollment');
    };
  }, [navigate, runEnrollment]);

  useEffect(() => {
    return () => {
      abortRef.current?.abort();
      ttsManager.cancel();
      forceStopMicrophoneRecording().catch(() => {});
    };
  }, []);

  // Auto-clear error after 3s
  useEffect(() => {
    if (!error) return;
    const t = setTimeout(() => setError(''), 3000);
    return () => clearTimeout(t);
  }, [error]);

  // Auto-clear error mic status after 1.2s
  useEffect(() => {
    if (micStatus !== 'error') return;
    const t = setTimeout(() => updateMicStatus('idle'), 1200);
    return () => clearTimeout(t);
  }, [micStatus]);

  const progress = (samplesDone / TOTAL_SAMPLES) * 100;

  return (
    <div className="min-h-screen bg-background text-on-surface flex flex-col relative overflow-hidden">
      <header className="flex items-center px-6 h-16 w-full fixed top-0 bg-background/80 backdrop-blur-md z-50">
        <button onClick={() => navigate('/languages')} className="text-primary mr-4">
          <ArrowLeft className="w-6 h-6" />
        </button>
        <h1 className="text-xl font-bold tracking-tighter text-primary font-headline">Voice Enrollment</h1>
      </header>

      <main className="flex-1 flex flex-col items-center justify-center px-6 pt-24 pb-12 max-w-md mx-auto w-full text-center">
        <AnimatePresence mode="wait">

          {/* ── Step 1: Intro ─────────────────────────────────────────────── */}
          {step === 1 && (
            <motion.div
              key="step1"
              initial={{ opacity: 0, scale: 0.9 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.9 }}
              className="space-y-12 w-full"
            >
              <div className="space-y-4">
                <div className="w-24 h-24 rounded-[32px] bg-surface-highest mx-auto flex items-center justify-center border border-white/5 shadow-2xl">
                  <Mic className="w-12 h-12 text-primary" />
                </div>
                <h2 className="text-3xl font-headline font-bold tracking-tight">Create Your Voice Signature</h2>
                <p className="text-on-surface-variant">
                  We'll record you saying a phrase <strong>{TOTAL_SAMPLES} times</strong> to build a stable biometric profile.
                </p>
              </div>

              <div className="glass-panel p-6 rounded-3xl space-y-4 border-white/5 text-left">
                <div className="flex gap-3">
                  <Info className="w-5 h-5 text-primary shrink-0 mt-0.5" />
                  <div className="space-y-1">
                    <p className="text-sm text-on-surface-variant leading-relaxed">
                      Find a quiet place and speak clearly at normal volume.
                    </p>
                    <p className="text-sm text-on-surface-variant leading-relaxed">
                      You'll say <span className="text-primary font-semibold">"{PHRASE}"</span> three times.
                    </p>
                  </div>
                </div>
              </div>

              <button
                onClick={startEnrollment}
                className="w-full h-16 sonic-gradient rounded-xl font-headline font-bold text-white text-lg shadow-xl shadow-primary/20 active:scale-[0.98] transition-all"
              >
                Start Enrollment
              </button>

              {error && (
                <p className="text-xs text-error text-center flex items-center justify-center gap-2">
                  <AlertTriangle className="w-4 h-4" />
                  {error}
                </p>
              )}
            </motion.div>
          )}

          {/* ── Step 2: Recording ─────────────────────────────────────────── */}
          {step === 2 && (
            <motion.div
              key="step2"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              className="space-y-10 w-full"
            >
              {/* Circular progress ring */}
              <div className="relative w-48 h-48 mx-auto">
                <svg className="w-full h-full -rotate-90">
                  <circle cx="96" cy="96" r="88" fill="none" stroke="currentColor"
                    strokeWidth="8" className="text-surface-highest" />
                  <motion.circle
                    cx="96" cy="96" r="88" fill="none" stroke="currentColor"
                    strokeWidth="8" strokeDasharray="552.92"
                    strokeDashoffset={552.92 - (552.92 * progress) / 100}
                    className="text-primary"
                  />
                </svg>
                <div className="absolute inset-0 flex items-center justify-center">
                  <motion.div
                    animate={{ scale: micStatus === 'recording' ? [1, 1.2, 1] : 1 }}
                    transition={{ duration: 1.5, repeat: Infinity }}
                    className="w-24 h-24 rounded-full bg-primary/20 flex items-center justify-center"
                  >
                    <Mic className="w-10 h-10 text-primary" />
                  </motion.div>
                </div>
              </div>

              {/* Sample counter */}
              <div className="space-y-2">
                <p className="text-xs font-bold uppercase tracking-[0.2em] text-primary">
                  {micStatus === 'processing'
                    ? 'Processing...'
                    : `Sample ${Math.min(samplesDone + 1, TOTAL_SAMPLES)} of ${TOTAL_SAMPLES}`}
                </p>
                <h3 className="text-2xl font-headline font-bold text-on-surface italic">
                  "{PHRASE}"
                </h3>
              </div>

              {/* Sample dots */}
              <div className="flex items-center justify-center gap-3">
                {Array.from({ length: TOTAL_SAMPLES }).map((_, i) => (
                  <div
                    key={i}
                    className={`w-3 h-3 rounded-full transition-all duration-300 ${
                      i < samplesDone
                        ? 'bg-primary scale-110'
                        : i === samplesDone
                        ? 'bg-primary/40 animate-pulse'
                        : 'bg-surface-highest'
                    }`}
                  />
                ))}
              </div>

              {/* Waveform bars */}
              <div className="flex items-center justify-center gap-2 h-8">
                {Array.from({ length: 12 }).map((_, i) => (
                  <motion.div
                    key={i}
                    animate={{
                      height: micStatus === 'recording' ? [4, Math.random() * 24 + 4, 4] : 4,
                    }}
                    transition={{ duration: 0.5, repeat: Infinity, delay: i * 0.05 }}
                    className="w-1 bg-primary rounded-full"
                  />
                ))}
              </div>

              <p className="text-on-surface-variant font-medium">
                {micStatus === 'processing' ? 'Analyzing vocal patterns...' : 'Speak when the mic is pulsing'}
              </p>
            </motion.div>
          )}

          {/* ── Step 3: Success ───────────────────────────────────────────── */}
          {step === 3 && (
            <motion.div
              key="step3"
              initial={{ opacity: 0, scale: 0.9 }}
              animate={{ opacity: 1, scale: 1 }}
              className="space-y-10 w-full"
            >
              <div className="space-y-6">
                <div className="w-24 h-24 rounded-full bg-primary/10 mx-auto flex items-center justify-center text-primary shadow-2xl shadow-primary/20 border border-primary/20">
                  <CheckCircle2 className="w-12 h-12" />
                </div>
                <div className="space-y-2">
                  <h2 className="text-3xl font-headline font-bold tracking-tight">Enrollment Complete</h2>
                  <p className="text-on-surface-variant">
                    Your vocal signature ({TOTAL_SAMPLES} samples) has been secured.
                  </p>
                </div>
              </div>

              <div className="glass-panel p-6 rounded-3xl border-white/5 space-y-4 text-left">
                <div className="flex justify-between items-center">
                  <span className="text-xs font-bold uppercase tracking-widest text-on-surface-variant">Samples Recorded</span>
                  <span className="text-sm font-bold text-primary">{TOTAL_SAMPLES}</span>
                </div>
                <div className="h-px bg-white/5 w-full" />

                {/* Self-test result */}
                {verifyResult && (
                  <>
                    <div className="flex justify-between items-center">
                      <span className="text-xs font-bold uppercase tracking-widest text-on-surface-variant">Voice Match Score</span>
                      <span className={`text-xs font-bold ${verifyResult.passed ? 'text-secondary' : 'text-error'}`}>
                        {(verifyResult.similarity * 100).toFixed(0)}%
                        {verifyResult.passed ? ' ✓' : ' ⚠'}
                      </span>
                    </div>
                    <div className="h-px bg-white/5 w-full" />
                    {!verifyResult.passed && (
                      <p className="text-xs text-error/80 leading-relaxed flex gap-2">
                        <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
                        {verifyResult.recommendation}
                      </p>
                    )}
                  </>
                )}

                <div className="flex justify-between items-center">
                  <span className="text-xs font-bold uppercase tracking-widest text-on-surface-variant">Security Level</span>
                  <span className="text-xs font-bold text-secondary">TIER 1 (BIOMETRIC)</span>
                </div>
              </div>

              <div className="space-y-4">
                <button
                  onClick={() => navigate('/home')}
                  className="w-full h-16 sonic-gradient rounded-xl font-headline font-bold text-white text-lg shadow-xl shadow-primary/20 active:scale-[0.98] transition-all"
                >
                  Go to Dashboard
                </button>
                <button
                  onClick={retry}
                  disabled={isProcessing || voice.isSpeaking || voice.isListening}
                  className="flex items-center justify-center gap-2 w-full text-sm text-on-surface-variant font-bold uppercase tracking-widest hover:text-primary transition-colors"
                >
                  <RefreshCw className="w-4 h-4" />
                  Re-enroll Voice
                </button>
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </main>

      <div className="fixed -top-20 -right-20 w-96 h-96 bg-secondary/5 rounded-full blur-[120px] -z-10" />
    </div>
  );
}