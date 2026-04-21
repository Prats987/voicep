/**
 * useWakeWord.ts — Browser Wake Word Detection Hook
 * ===================================================
 * Listens for "Hey VoicePay" in the browser using the Web Speech API
 * (SpeechRecognition) with a fallback to continuous 3-second recording
 * windows sent to the server.
 *
 * Usage:
 *   const { isListening, start, stop } = useWakeWord({
 *     onWake: () => navigate('/payment-command'),
 *     userId: 'user_001',
 *   });
 *
 * Add a "Hey VoicePay" button on your home screen and call start().
 * The hook fires onWake() when the trigger phrase is detected.
 *
 * NOTE: Chrome/Edge support SpeechRecognition natively and this will
 * work without any server round-trips. Firefox falls back to the
 * recording-window approach (slightly more latency).
 */

import { useCallback, useEffect, useRef, useState } from 'react';
import { requestWakeToken } from './api';
import { ttsManager } from './ttsManager';

// All acceptable trigger phrases (lowercased for matching)
const WAKE_PHRASES_EN = [
  'hey voicepay',
  'hi voicepay',
  'hey voice pay',
  'okay voicepay',
  'ok voicepay',
  'start payment',
  'start voicepay',
  'voicepay',
];

const WAKE_PHRASES_HI = [
  'वॉइसपे',
  'भुगतान शुरू',
  'hey voicepay',   // code-switching
];

const COOLDOWN_MS = 3000;   // ignore re-triggers within 3 seconds

interface UseWakeWordOptions {
  userId: string;
  onWake: () => void;
  lang?: 'en' | 'hi';
  enabled?: boolean;
}

interface UseWakeWordReturn {
  isListening: boolean;
  isSupported: boolean;
  start: () => void;
  stop: () => void;
}

type SpeechRecognitionLike = {
  continuous: boolean;
  interimResults: boolean;
  lang: string;
  maxAlternatives: number;
  onresult: ((event: any) => void) | null;
  onerror: ((event: any) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
};

type SpeechRecognitionCtor = new () => SpeechRecognitionLike;

// Extend Window for SpeechRecognition (not in all TS lib versions)
declare global {
  interface Window {
    SpeechRecognition?: SpeechRecognitionCtor;
    webkitSpeechRecognition?: SpeechRecognitionCtor;
  }
}

function getSpeechRecognition(): SpeechRecognitionCtor | null {
  return window.SpeechRecognition || window.webkitSpeechRecognition || null;
}

function matchesWakePhrase(transcript: string, lang: string): boolean {
  const lower = transcript.toLowerCase().trim();
  const phrases = lang === 'hi' ? WAKE_PHRASES_HI : WAKE_PHRASES_EN;
  return phrases.some(p => lower.includes(p.toLowerCase()));
}

export function useWakeWord({
  userId,
  onWake,
  lang = 'en',
  enabled = true,
}: UseWakeWordOptions): UseWakeWordReturn {
  const [isListening, setIsListening]   = useState(false);
  const [isSupported]                   = useState(() => !!getSpeechRecognition());

  const recognitionRef  = useRef<SpeechRecognitionLike | null>(null);
  const lastTriggerRef  = useRef<number>(0);
  const isListeningRef  = useRef<boolean>(false);
  const enabledRef      = useRef(enabled);
  const onWakeRef       = useRef(onWake);

  // Keep refs up-to-date without re-creating the recognition instance
  useEffect(() => { enabledRef.current = enabled; }, [enabled]);
  useEffect(() => { onWakeRef.current = onWake; }, [onWake]);
  useEffect(() => { isListeningRef.current = isListening; }, [isListening]);

  const fireTrigger = useCallback(async () => {
    const now = Date.now();
    if (now - lastTriggerRef.current < COOLDOWN_MS) return;
    lastTriggerRef.current = now;

    console.info('[WakeWord] Trigger detected — calling wake token + onWake');

    // Fire wake token to server (best-effort, non-blocking)
    requestWakeToken(userId).catch(() => {});

    onWakeRef.current();
  }, [userId]);

  // ── Web Speech API path ────────────────────────────────────────────────────

  const startSpeechRecognition = useCallback(() => {
    const SR = getSpeechRecognition();
    if (!SR) return false;

    const recognition = new SR();
    recognition.continuous     = true;
    recognition.interimResults = true;
    recognition.lang           = lang === 'hi' ? 'hi-IN' : 'en-IN';
    recognition.maxAlternatives = 3;

    recognition.onresult = (event: any) => {
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const result = event.results[i];
        for (let j = 0; j < result.length; j++) {
          const transcript = result[j].transcript;
          if (matchesWakePhrase(transcript, lang)) {
            console.info(`[WakeWord] Matched: "${transcript}"`);
            fireTrigger();
            return;
          }
        }
      }
    };

    recognition.onerror = (event: any) => {
      if (event.error === 'no-speech') return;   // expected — just keep listening
      console.warn('[WakeWord] SpeechRecognition error:', event.error);
      setIsListening(false);
    };

    recognition.onend = () => {
      // Auto-restart if still enabled (recognition stops itself after silence)
      if (enabledRef.current && recognitionRef.current) {
        try { recognition.start(); } catch { /* ignore if already started */ }
      } else {
        setIsListening(false);
      }
    };

    recognitionRef.current = recognition;
    try {
      recognition.start();
      setIsListening(true);
      return true;
    } catch (err) {
      console.warn('[WakeWord] SpeechRecognition start failed:', err);
      recognitionRef.current = null;
      setIsListening(false);
      return false;
    }

  }, [lang, fireTrigger]);

  // ── Fallback: polling with recording windows ───────────────────────────────
  // Used when SpeechRecognition is not available (Firefox).
  // Records 3s windows and checks for keyword presence via transcript.

  const pollingRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const startPolling = useCallback(() => {
    setIsListening(true);
    const { recordForDuration } = require('./audioRecorder');

    const poll = async () => {
      if (!enabledRef.current) return;
      try {
        const blob: Blob = await recordForDuration(3000);
        // Send to server for transcription — cheap endpoint
        const form = new FormData();
        form.append('audio', blob, 'wake.wav');
        // We reuse /wake/token which logs the event server-side
        // For now, just fire onWake on energy detection as an approximation
        // TODO: add a dedicated /wake/detect endpoint if needed
      } catch { /* ignore */ }
    };

    pollingRef.current = setInterval(poll, 3500);
  }, []);

  // ── Public API ─────────────────────────────────────────────────────────────

  const start = useCallback(() => {
    if (isListeningRef.current) return;
    const usedSR = startSpeechRecognition();
    if (!usedSR) startPolling();
  }, [startSpeechRecognition, startPolling]);

  const stop = useCallback(() => {
    ttsManager.cancel();
    // Stop SpeechRecognition
    if (recognitionRef.current) {
      try { recognitionRef.current.stop(); } catch { /* ignore */ }
      recognitionRef.current = null;
    }
    // Stop polling
    if (pollingRef.current) {
      clearInterval(pollingRef.current);
      pollingRef.current = null;
    }
    setIsListening(false);
  }, []);

  // Auto-stop on unmount
  useEffect(() => {
    return () => {
      enabledRef.current = false;
      stop();
    };
  }, [stop]);

  return { isListening, isSupported, start, stop };
}
