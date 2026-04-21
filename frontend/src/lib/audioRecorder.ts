export type RecorderErrorCode = 'unsupported' | 'permission_denied' | 'device_error' | 'empty_audio';

export class RecorderError extends Error {
  code: RecorderErrorCode;

  constructor(code: RecorderErrorCode, message: string) {
    super(message);
    this.code = code;
  }
}

type ActiveRecorder = {
  stream: MediaStream;
  mediaRecorder: MediaRecorder;
  chunks: BlobPart[];
  audioContext: AudioContext;
  analyser: AnalyserNode;
  sourceNode: MediaStreamAudioSourceNode;
};

let activeRecorder: ActiveRecorder | null = null;
const TARGET_SAMPLE_RATE = 16000;
const TARGET_CHANNELS = 1;
const STANDARD_RECORDING_MS = 3000;
const IS_DEV = import.meta.env.DEV;
const DEFAULT_RECORDING_SETTINGS = {
  maxDurationMs: 5000,
  silenceThreshold: 0.02,
  silenceMs: 800,
  minDurationMs: 1200,
} as const;

function devLog(tag: string, payload: Record<string, unknown>): void {
  if (!IS_DEV) return;
  console.info(`[AUDIO][${tag}]`, payload);
}

function stopTracks(stream: MediaStream): void {
  stream.getTracks().forEach((track) => track.stop());
}

export function isMicrophoneRecording(): boolean {
  return Boolean(activeRecorder && activeRecorder.mediaRecorder.state === 'recording');
}

export async function forceStopMicrophoneRecording(): Promise<void> {
  const current = activeRecorder;
  if (!current) return;
  try {
    if (current.mediaRecorder.state === 'recording') {
      current.mediaRecorder.stop();
    }
  } catch {
    // Best effort stop for overlap safety.
  } finally {
    stopTracks(current.stream);
    current.sourceNode.disconnect();
    await current.audioContext.close();
    activeRecorder = null;
    devLog('FORCE_STOP', {});
  }
}

function encodeWavFromAudioBuffer(audioBuffer: AudioBuffer): Blob {
  const channels = TARGET_CHANNELS;
  const sampleRate = TARGET_SAMPLE_RATE;
  const pcm = audioBuffer.getChannelData(0);
  const bitsPerSample = 16;
  const bytesPerSample = bitsPerSample / 8;
  const dataSize = pcm.length * bytesPerSample * channels;
  const buffer = new ArrayBuffer(44 + dataSize);
  const view = new DataView(buffer);

  const writeString = (offset: number, value: string) => {
    for (let i = 0; i < value.length; i += 1) view.setUint8(offset + i, value.charCodeAt(i));
  };

  writeString(0, 'RIFF');
  view.setUint32(4, 36 + dataSize, true);
  writeString(8, 'WAVE');
  writeString(12, 'fmt ');
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, channels, true);
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * channels * bytesPerSample, true);
  view.setUint16(32, channels * bytesPerSample, true);
  view.setUint16(34, bitsPerSample, true);
  writeString(36, 'data');
  view.setUint32(40, dataSize, true);

  let offset = 44;
  for (let i = 0; i < pcm.length; i += 1) {
    const sample = Math.max(-1, Math.min(1, pcm[i]));
    view.setInt16(offset, sample < 0 ? sample * 0x8000 : sample * 0x7fff, true);
    offset += 2;
  }

  return new Blob([buffer], { type: 'audio/wav' });
}

async function to16kMono(audioBuffer: AudioBuffer): Promise<AudioBuffer> {
  const offline = new OfflineAudioContext(TARGET_CHANNELS, Math.ceil(audioBuffer.duration * TARGET_SAMPLE_RATE), TARGET_SAMPLE_RATE);
  const source = offline.createBufferSource();
  source.buffer = audioBuffer;
  source.connect(offline.destination);
  source.start(0);
  return offline.startRendering();
}

async function blobToWav(blob: Blob): Promise<Blob> {
  const arrayBuffer = await blob.arrayBuffer();
  const context = new AudioContext();
  try {
    const decoded = await context.decodeAudioData(arrayBuffer.slice(0));
    const standardized = await to16kMono(decoded);
    return encodeWavFromAudioBuffer(standardized);
  } finally {
    await context.close();
  }
}

export async function getAudioBlobMetadata(blob: Blob): Promise<{
  sizeBytes: number;
  durationMs: number;
  format: string;
  sampleRate: number;
  channels: number;
}> {
  const arrayBuffer = await blob.arrayBuffer();
  const context = new AudioContext();
  try {
    const decoded = await context.decodeAudioData(arrayBuffer.slice(0));
    return {
      sizeBytes: blob.size,
      durationMs: Math.round(decoded.duration * 1000),
      format: blob.type || 'audio/wav',
      sampleRate: decoded.sampleRate,
      channels: decoded.numberOfChannels,
    };
  } finally {
    await context.close();
  }
}

export async function startMicrophoneRecording(): Promise<void> {
  if (!navigator?.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
    throw new RecorderError('unsupported', 'Microphone recording is not supported in this browser.');
  }

  // Ensure previous recorder state is fully cleared before starting a new one.
  if (activeRecorder) {
    await forceStopMicrophoneRecording();
  }

  try {
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: {
        channelCount: TARGET_CHANNELS,
        sampleRate: TARGET_SAMPLE_RATE,
      },
    });
    const mediaRecorder = new MediaRecorder(stream);
    const audioContext = new AudioContext();
    const analyser = audioContext.createAnalyser();
    analyser.fftSize = 2048;
    const sourceNode = audioContext.createMediaStreamSource(stream);
    sourceNode.connect(analyser);
    const chunks: BlobPart[] = [];
    mediaRecorder.ondataavailable = (event: BlobEvent) => {
      if (event.data.size > 0) chunks.push(event.data);
    };
    activeRecorder = { stream, mediaRecorder, chunks, audioContext, analyser, sourceNode };
    devLog('RECORDING_START', { mimeType: mediaRecorder.mimeType || 'unknown' });
    mediaRecorder.start();
  } catch (error) {
    const message = error instanceof Error ? error.message : 'Unable to access microphone.';
    if (message.toLowerCase().includes('permission') || message.toLowerCase().includes('denied')) {
      throw new RecorderError('permission_denied', 'Microphone permission was denied.');
    }
    throw new RecorderError('device_error', 'Could not start microphone recording.');
  }
}

export async function stopMicrophoneRecording(): Promise<Blob> {
  const current = activeRecorder;
  if (!current) throw new RecorderError('device_error', 'No active recording session.');

  const cleanup = async () => {
    try {
      stopTracks(current.stream);
      current.sourceNode.disconnect();
      await current.audioContext.close();
    } catch {
      // Best effort cleanup.
    } finally {
      if (activeRecorder === current) {
        activeRecorder = null;
      }
    }
  };

  try {
    const blob = await new Promise<Blob>((resolve, reject) => {
      let done = false;
      const finishResolve = (value: Blob) => {
        if (done) return;
        done = true;
        resolve(value);
      };
      const finishReject = (error: Error) => {
        if (done) return;
        done = true;
        reject(error);
      };

      const stopTimeout = window.setTimeout(() => {
        finishReject(new RecorderError('device_error', 'Recording stop timed out. Please retry.'));
      }, 5000);

      current.mediaRecorder.onstop = async () => {
        window.clearTimeout(stopTimeout);
        try {
          const sourceBlob = new Blob(current.chunks, { type: current.mediaRecorder.mimeType || 'audio/webm' });
          if (!sourceBlob.size) {
            finishReject(new RecorderError('empty_audio', 'No audio captured. Please try again.'));
            return;
          }
          const wavBlob = await blobToWav(sourceBlob);
          devLog('RECORDING_STOP', {
            sourceSizeBytes: sourceBlob.size,
            sourceType: sourceBlob.type || 'audio/webm',
            wavSizeBytes: wavBlob.size,
            wavType: wavBlob.type,
          });
          finishResolve(wavBlob);
        } catch {
          finishReject(new RecorderError('device_error', 'Failed to process recorded audio.'));
        }
      };

      current.mediaRecorder.onerror = () => {
        window.clearTimeout(stopTimeout);
        finishReject(new RecorderError('device_error', 'Recording failed.'));
      };

      try {
        if (current.mediaRecorder.state === 'recording') {
          current.mediaRecorder.stop();
        } else {
          window.clearTimeout(stopTimeout);
          finishReject(new RecorderError('device_error', 'Recorder was not in recording state.'));
        }
      } catch {
        window.clearTimeout(stopTimeout);
        finishReject(new RecorderError('device_error', 'Could not stop recording cleanly.'));
      }
    });

    return blob;
  } finally {
    await cleanup();
  }
}

function currentLevel(analyser: AnalyserNode): number {
  const values = new Uint8Array(analyser.fftSize);
  analyser.getByteTimeDomainData(values);
  let sumSquares = 0;
  for (let i = 0; i < values.length; i += 1) {
    const normalized = (values[i] - 128) / 128;
    sumSquares += normalized * normalized;
  }
  return Math.sqrt(sumSquares / values.length);
}

export async function recordForDuration(durationMs: number): Promise<Blob> {
  await startMicrophoneRecording();
  await new Promise((resolve) => setTimeout(resolve, durationMs));
  return stopMicrophoneRecording();
}

export async function recordStandardVoiceSample(): Promise<Blob> {
  devLog('STANDARD_RECORDING_SETTINGS', {
    durationMs: STANDARD_RECORDING_MS,
    sampleRate: TARGET_SAMPLE_RATE,
    channels: TARGET_CHANNELS,
    format: 'audio/wav pcm16',
  });
  return recordForDuration(STANDARD_RECORDING_MS);
}

export async function recordUntilSilenceOrMax(
  maxDurationMs = 5000,
  silenceThreshold = 0.02,
  silenceMs = 800,
  minDurationMs = 1200
): Promise<Blob> {
  devLog('RECORDING_SETTINGS', {
    maxDurationMs,
    silenceThreshold,
    silenceMs,
    minDurationMs,
    defaults: DEFAULT_RECORDING_SETTINGS,
  });
  await startMicrophoneRecording();
  const startedAt = Date.now();
  let silentSince: number | null = null;

  await new Promise<void>((resolve) => {
    const tick = () => {
      const current = activeRecorder;
      if (!current) return resolve();
      const elapsed = Date.now() - startedAt;
      const level = currentLevel(current.analyser);
      const isSilent = level < silenceThreshold && elapsed >= minDurationMs;
      if (isSilent) {
        if (silentSince === null) silentSince = Date.now();
      } else {
        silentSince = null;
      }

      const silenceElapsed = silentSince ? Date.now() - silentSince : 0;
      if (elapsed >= maxDurationMs || silenceElapsed >= silenceMs) {
        devLog('SILENCE_DETECTED_STOP', { elapsedMs: elapsed, level, silenceElapsedMs: silenceElapsed });
        return resolve();
      }
      window.setTimeout(tick, 100);
    };
    tick();
  });

  return stopMicrophoneRecording();
}
