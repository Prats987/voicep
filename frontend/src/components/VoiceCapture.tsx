import { motion, AnimatePresence } from 'motion/react';
import { X, Mic, Shield } from 'lucide-react';
import { useRef, useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { payConfirm, payStart } from '../lib/api';
import { getFlowState, updateFlowState } from '../lib/flowStore';
import {
  forceStopMicrophoneRecording,
  getAudioBlobMetadata,
  isMicrophoneRecording,
  recordStandardVoiceSample,
} from '../lib/audioRecorder';
import { voiceController } from '../lib/voiceController';
import { parseAmount, parseConfirmation, parseRecipient } from '../lib/voiceIntent';
import { ttsManager } from '../lib/ttsManager';

type MicStatus = 'idle' | 'recording' | 'processing' | 'error';
type VoiceState = 'idle' | 'ask_recipient' | 'ask_amount' | 'confirm' | 'processing' | 'success' | 'error';
const IS_DEV = import.meta.env.DEV;
type SpeechResult = { transcript: string; audioBlob: Blob };

export default function VoiceCapture() {
  const navigate = useNavigate();
  const [error, setError] = useState('');
  const [micStatus, setMicStatus] = useState<MicStatus>('idle');
  const [voiceState, setVoiceState] = useState<VoiceState>('idle');
  const [isProcessing, setIsProcessing] = useState(false);
  const flowStartedRef = useRef(false);

  const updateMicStatus = (next: MicStatus) => {
    setMicStatus((prev) => {
      if (IS_DEV && prev !== next) {
        console.info('[MIC][STATE_TRANSITION]', { screen: 'VoiceCapture', from: prev, to: next });
      }
      return next;
    });
  };

  const setFlowState = (next: VoiceState) => {
    setVoiceState((prev) => {
      if (IS_DEV && prev !== next) {
        console.info('[VOICE_FLOW][STATE_TRANSITION]', { from: prev, to: next });
      }
      console.log('STEP:', next);
      return next;
    });
  };

  const speakAndWait = async (text: string): Promise<void> => {
    if (isMicrophoneRecording()) {
      await forceStopMicrophoneRecording();
    }
    console.info('Speaking started');
    await voiceController.speak(text, 'en');
    console.info('Speaking ended');
  };

  const listenWithSpeech = async (): Promise<SpeechResult> => {
    if (voiceController.getState().isSpeaking) {
      throw new Error('Cannot listen while system is speaking.');
    }

    updateMicStatus('recording');
    console.info('Listening started');
    console.info('[VOICE_FLOW][LISTEN_START]', {});
    const transcriptPromise = voiceController.startListening({
      lang: 'en-IN',
      timeoutMs: 3500,
    });

    const blobPromise = recordStandardVoiceSample();
    const [transcript, audioBlob] = await Promise.all([transcriptPromise, blobPromise]);
    const metadata = await getAudioBlobMetadata(audioBlob);
    updateMicStatus('processing');
    console.info('[VOICE_FLOW][LISTEN_STOP]', { transcript, ...metadata });
    return { transcript, audioBlob };
  };

  const captureWithRetry = async <T,>(
    parser: (text: string) => T | null,
    prompt: string,
    retryPrompt: string
  ): Promise<{ value: T; audioBlob: Blob }> => {
    for (let attempt = 0; attempt < 3; attempt += 1) {
      await speakAndWait(attempt === 0 ? prompt : retryPrompt);
      const result = await listenWithSpeech();
      const parsed = parser(result.transcript);
      if (parsed !== null) return { value: parsed, audioBlob: result.audioBlob };
      if (attempt < 2) {
        await speakAndWait("I didn't understand, please repeat");
      }
    }
    throw new Error('Unable to understand your response.');
  };

  useEffect(() => {
    const run = async () => {
      if (flowStartedRef.current || isProcessing) return;
      flowStartedRef.current = true;
      if (!voiceController.startVoiceFlow('voice_capture')) {
        setError('Another voice flow is active. Please try again.');
        return;
      }
      setIsProcessing(true);
      try {
        const flow = getFlowState();
        console.info('[VOICE_FLOW][CONTEXT]', { userId: flow.userId });
        setFlowState('ask_recipient');
        const recipientResult = await captureWithRetry(
          parseRecipient,
          'Who do you want to send money to?',
          'Please tell me the recipient name.'
        );
        const recipient = recipientResult.value;

        setFlowState('ask_amount');
        const amountResult = await captureWithRetry(
          parseAmount,
          `How much do you want to send to ${recipient}?`,
          'Please speak the amount in rupees.'
        );
        const amount = amountResult.value;

        setFlowState('confirm');
        const confirmResult = await captureWithRetry(
          parseConfirmation,
          `You want to send rupees ${amount} to ${recipient}. Say yes to continue or no to cancel.`,
          'Please say yes to continue or no to cancel.'
        );
        if (!confirmResult.value) {
          throw new Error('Payment cancelled by user.');
        }

        setFlowState('processing');
        await speakAndWait(`Please say: send ${amount} rupees to ${recipient}`);
        const commandAudio = (await listenWithSpeech()).audioBlob;
        const result = await payStart(flow.userId, commandAudio);
        console.info('[VOICE_FLOW][PAY_START_RESPONSE]', {
          userId: flow.userId,
          sessionId: result.session_id,
          gatesPassed: result.gates_passed,
        });
        updateMicStatus('idle');
        updateFlowState({
          paymentSession: {
            sessionId: result.session_id,
            phrase: result.phrase,
            message: result.message,
            gatesPassed: result.gates_passed,
            intent: {
              amount: result.intent.amount,
              recipient: result.intent.recipient,
              lang: result.detected_lang,
              confidence: result.intent.confidence,
            },
          },
          paymentResult: undefined,
        });

        await speakAndWait(`Repeat this phrase to confirm: ${result.phrase}`);
        const phraseAudio = (await listenWithSpeech()).audioBlob;
        const confirmResponse = await payConfirm(result.session_id, phraseAudio);
        console.info('[VOICE_FLOW][PAY_CONFIRM_RESPONSE]', {
          sessionId: result.session_id,
          success: confirmResponse.success,
          txRef: confirmResponse.tx_ref,
        });
        updateFlowState({
          paymentResult: {
            txRef: confirmResponse.tx_ref,
            amount: confirmResponse.amount,
            recipient: confirmResponse.recipient,
            message: confirmResponse.message,
            voiceHash: confirmResponse.voice_hash,
            block: confirmResponse.block,
          },
        });
        setFlowState('success');
        await speakAndWait(confirmResponse.message || 'Payment successful.');
        navigate('/payment-success');
      } catch (err) {
        setFlowState('error');
        updateMicStatus('error');
        setError(err instanceof Error ? err.message : 'Unable to start payment.');
        await speakAndWait("I didn't understand, please repeat");
        setTimeout(() => {
          updateMicStatus('idle');
          navigate('/payment-failed');
        }, 1200);
      } finally {
        setIsProcessing(false);
      }
    };
    run();

    return () => {
      voiceController.stopVoiceFlow('voice_capture');
    };
  }, [navigate, isProcessing]);

  useEffect(() => {
    return () => {
      ttsManager.cancel();
      forceStopMicrophoneRecording().catch(() => {});
      voiceController.stopVoiceFlow('voice_capture');
    };
  }, []);

  return (
    <div className="min-h-screen bg-background text-on-surface flex flex-col relative overflow-hidden">
      {/* Immersive Background */}
      <div className="absolute inset-0 z-0">
        <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[150%] h-[150%]">
          <motion.div 
            animate={{ 
              scale: [1, 1.1, 1],
              opacity: [0.1, 0.2, 0.1]
            }}
            transition={{ duration: 4, repeat: Infinity, ease: "easeInOut" }}
            className="absolute inset-0 bg-[radial-gradient(circle_at_center,var(--color-primary)_0%,transparent_70%)]"
          />
        </div>
      </div>

      <header className="relative z-10 flex justify-end p-6">
        <button 
          onClick={() => navigate('/home')}
          className="w-12 h-12 rounded-full bg-surface-highest/50 backdrop-blur-md flex items-center justify-center text-on-surface hover:bg-surface-high transition-colors"
        >
          <X className="w-6 h-6" />
        </button>
      </header>

      <main className="relative z-10 flex-1 flex flex-col items-center justify-center px-8 text-center">
        <motion.div 
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          className="space-y-12 w-full max-w-md"
        >
          <div className="space-y-4">
            <h2 className="text-4xl font-headline font-bold tracking-tight">Listening...</h2>
            <p className="text-primary font-bold uppercase tracking-[0.2em] text-sm">Please say your payment phrase</p>
          </div>

          {/* Live Waveform Visualizer */}
          <div className="flex items-center justify-center gap-2 h-32">
            {[...Array(24)].map((_, i) => (
              <motion.div
                key={i}
                animate={{ 
                  height: [
                    Math.random() * 20 + 10, 
                    Math.random() * 80 + 20, 
                    Math.random() * 20 + 10
                  ] 
                }}
                transition={{ 
                  duration: 0.4, 
                  repeat: Infinity, 
                  delay: i * 0.03,
                  ease: "easeInOut"
                }}
                className="w-1.5 bg-primary rounded-full shadow-[0_0_15px_rgba(167,165,255,0.5)]"
              />
            ))}
          </div>

          <div className="space-y-6">
            <div className="glass-panel p-6 rounded-[32px] border-white/5 inline-flex items-center gap-3">
              <Shield className="w-5 h-5 text-secondary" />
              <span className="text-sm font-medium text-on-surface-variant">Vocal Biometric Gate Active</span>
            </div>
            
            <p className="text-on-surface-variant italic text-lg">
              "Authorize payment of ₹ 1,200 to Sarah"
            </p>
            {error && <p className="text-xs text-error">{error}</p>}
          </div>
        </motion.div>
      </main>

      <footer className="relative z-10 p-12 flex flex-col items-center gap-4">
        <div className="w-20 h-20 rounded-full bg-primary/10 flex items-center justify-center border border-primary/20">
          <motion.div 
            animate={{ scale: [1, 1.2, 1] }}
            transition={{ duration: 1, repeat: Infinity }}
            className="w-12 h-12 rounded-full bg-primary flex items-center justify-center text-white shadow-2xl shadow-primary/40"
          >
            <Mic className="w-6 h-6" />
          </motion.div>
        </div>
        <p className="text-[10px] font-bold uppercase tracking-widest text-on-surface-variant/50">Secure Sonic Channel 0x44</p>
      </footer>
    </div>
  );
}
