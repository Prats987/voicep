import { useSyncExternalStore } from 'react';
import { ttsManager } from './ttsManager';

export type VoiceLanguage = 'en' | 'hi';

type VoiceControllerState = {
  isSpeaking: boolean;
  isListening: boolean;
  activeFlow: string | null;
};

type ListeningOptions = {
  lang?: string;
  timeoutMs?: number;
};

type SpeechRecognitionInstance = {
  lang: string;
  interimResults: boolean;
  maxAlternatives: number;
  onresult: ((event: any) => void) | null;
  onerror: ((event: any) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
};

type BrowserSpeechRecognition = new () => SpeechRecognitionInstance;

const IS_DEV = import.meta.env.DEV;

function devLog(tag: string, payload: Record<string, unknown>): void {
  if (!IS_DEV) return;
  console.info(`[VOICE_CONTROLLER][${tag}]`, payload);
}

function toVoiceLocale(lang: VoiceLanguage): string {
  return lang === 'hi' ? 'hi-IN' : 'en-IN';
}

class VoiceController {
  private state: VoiceControllerState = {
    isSpeaking: false,
    isListening: false,
    activeFlow: null,
  };

  private listeners = new Set<() => void>();
  private recognition: SpeechRecognitionInstance | null = null;

  private emit(): void {
    this.listeners.forEach((listener) => listener());
  }

  private setState(patch: Partial<VoiceControllerState>): void {
    this.state = { ...this.state, ...patch };
    this.emit();
  }

  getState(): VoiceControllerState {
    return this.state;
  }

  subscribe = (listener: () => void): (() => void) => {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  };

  startVoiceFlow(flowName: string): boolean {
    const { activeFlow } = this.state;
    if (activeFlow && activeFlow !== flowName) {
      devLog('FLOW_REJECTED', { requested: flowName, activeFlow });
      return false;
    }
    this.setState({ activeFlow: flowName });
    devLog('FLOW_STARTED', { flowName });
    return true;
  }

  stopVoiceFlow(flowName?: string): void {
    if (flowName && this.state.activeFlow !== flowName) return;
    this.stopListening();
    this.cancelSpeak();
    this.setState({ activeFlow: null, isSpeaking: false, isListening: false });
    devLog('FLOW_STOPPED', { flowName: flowName || 'any' });
  }

  cancelSpeak(): void {
    ttsManager.cancel();
    this.setState({ isSpeaking: false });
  }

  async speak(text: string, lang: VoiceLanguage = 'en'): Promise<void> {
    if (typeof window === 'undefined') return;
    if (this.state.isListening) this.stopListening();

    this.setState({ isSpeaking: true });

    const locale = toVoiceLocale(lang);
    ttsManager.speak(text, locale);
    await ttsManager.waitForCurrent();

    this.setState({ isSpeaking: false });
  }

  async beep(durationMs = 300, frequency = 750): Promise<void> {
    if (typeof window === 'undefined') return;
    const AudioCtx = window.AudioContext || (window as Window & { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    if (!AudioCtx) return;

    const ctx = new AudioCtx();

    try {
      if (ctx.state === 'suspended') {
        await ctx.resume().catch(() => undefined);
      }
    } catch {
      // Best effort only.
    }

    const oscillator = ctx.createOscillator();
    const gain = ctx.createGain();

    oscillator.type = 'sine';
    oscillator.frequency.value = frequency;

    // Start silent
    gain.gain.setValueAtTime(0, ctx.currentTime);

    const now = ctx.currentTime;
    const attackEnd   = now + 0.015;          // 15ms attack
    const sustainEnd  = now + durationMs / 1000 - 0.06; // hold
    const releaseEnd  = now + durationMs / 1000;         // 60ms release

    gain.gain.linearRampToValueAtTime(0.22, attackEnd);   // ramp up cleanly
    gain.gain.setValueAtTime(0.22, sustainEnd);           // hold at peak
    gain.gain.linearRampToValueAtTime(0.0001, releaseEnd); // smooth tail

    oscillator.connect(gain);
    gain.connect(ctx.destination);

    oscillator.start(now);
    oscillator.stop(releaseEnd);

    await new Promise<void>((resolve) => {
      let done = false;
      const finish = () => {
        if (done) return;
        done = true;
        resolve();
      };
      const fallback = window.setTimeout(finish, durationMs + 300);
      oscillator.onended = () => {
        window.clearTimeout(fallback);
        finish();
      };
    });

    try {
      await ctx.close();
    } catch {
      // Ignore close failures.
    }
  }

  async startListening(options?: ListeningOptions): Promise<string> {
    if (typeof window === 'undefined') return '';
    if (this.state.isSpeaking) {
      throw new Error('Cannot start listening while speaking.');
    }

    if (this.state.isListening) {
      this.stopListening();
    }

    const SR = (window as Window & {
      SpeechRecognition?: BrowserSpeechRecognition;
      webkitSpeechRecognition?: BrowserSpeechRecognition;
    }).SpeechRecognition || (window as Window & {
      SpeechRecognition?: BrowserSpeechRecognition;
      webkitSpeechRecognition?: BrowserSpeechRecognition;
    }).webkitSpeechRecognition;

    if (!SR) return '';

    const lang = options?.lang || 'en-IN';
    const timeoutMs = options?.timeoutMs ?? 4500;

    this.setState({ isListening: true });
    const recognition = new SR();
    this.recognition = recognition;
    recognition.lang = lang;
    recognition.interimResults = false;
    recognition.maxAlternatives = 1;

    return new Promise<string>((resolve) => {
      let transcript = '';
      let done = false;

      const finish = (value: string) => {
        if (done) return;
        done = true;
        this.recognition = null;
        this.setState({ isListening: false });
        resolve(value);
      };

      recognition.onresult = (event: any) => {
        transcript = event.results?.[0]?.[0]?.transcript?.trim() || '';
      };
      recognition.onerror = () => finish('');
      recognition.onend = () => finish(transcript);
      recognition.start();

      window.setTimeout(() => {
        try {
          recognition.stop();
        } catch {
          finish(transcript);
        }
      }, timeoutMs);
    });
  }

  stopListening(): void {
    if (!this.recognition) {
      this.setState({ isListening: false });
      return;
    }
    try {
      this.recognition.stop();
    } catch {
      // noop
    } finally {
      this.recognition = null;
      this.setState({ isListening: false });
    }
  }
}

export const voiceController = new VoiceController();

export function useVoiceControllerState(): VoiceControllerState {
  return useSyncExternalStore(
    voiceController.subscribe,
    () => voiceController.getState(),
    () => voiceController.getState(),
  );
}
