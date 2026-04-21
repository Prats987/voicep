type TtsCleanup = () => void;

class TTSManager {
  private currentUtterance: SpeechSynthesisUtterance | null = null;
  private currentDone: Promise<void> = Promise.resolve();
  private resolveCurrentDone: (() => void) | null = null;

  private resolveLang(lang: string): string {
    if (!lang) return 'en-IN';
    if (lang.includes('-')) return lang;
    return lang === 'hi' ? 'hi-IN' : 'en-IN';
  }

  cancel(): void {
    if (typeof window !== 'undefined' && window.speechSynthesis) {
      window.speechSynthesis.cancel();
    }
    if (this.resolveCurrentDone) {
      this.resolveCurrentDone();
      this.resolveCurrentDone = null;
    }
    this.currentUtterance = null;
  }

  speak(text: string, lang = 'en'): TtsCleanup {
    this.cancel();

    if (typeof window === 'undefined' || !window.speechSynthesis || !text.trim()) {
      return () => {
        this.cancel();
      };
    }

    const synth = window.speechSynthesis;
    const locale = this.resolveLang(lang);
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = locale;
    utterance.rate = 1;
    utterance.pitch = 1;

    const voices = synth.getVoices();
    const preferred = voices.find((voice) => voice.lang.toLowerCase().startsWith(locale.toLowerCase()));
    if (preferred) utterance.voice = preferred;

    this.currentUtterance = utterance;
    this.currentDone = new Promise<void>((resolve) => {
      this.resolveCurrentDone = resolve;
    });

    let finished = false;
    const finish = () => {
      if (finished) return;
      finished = true;
      if (this.currentUtterance === utterance) {
        this.currentUtterance = null;
      }
      if (this.resolveCurrentDone) {
        this.resolveCurrentDone();
        this.resolveCurrentDone = null;
      }
    };

    // Failsafe: in some mobile/embedded browsers speech callbacks may never
    // fire; resolve anyway so the flow can continue to beep/record.
    const fallbackMs = Math.max(1800, Math.min(8000, 900 + text.length * 55));
    const fallbackTimer = window.setTimeout(() => {
      finish();
    }, fallbackMs);

    utterance.onend = () => {
      window.clearTimeout(fallbackTimer);
      finish();
    };
    utterance.onerror = () => {
      window.clearTimeout(fallbackTimer);
      finish();
    };

    try {
      // If synthesis was paused by browser state, resume first.
      if (synth.paused) synth.resume();
      synth.speak(utterance);
    } catch {
      window.clearTimeout(fallbackTimer);
      finish();
    }

    return () => {
      window.clearTimeout(fallbackTimer);
      this.cancel();
    };
  }

  async waitForCurrent(): Promise<void> {
    await this.currentDone;
  }
}

export const ttsManager = new TTSManager();
