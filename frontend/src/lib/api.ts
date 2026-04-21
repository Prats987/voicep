/**
 * lib/api.ts — VoicePay API Client (Browser / Vite + TypeScript)
 * ===============================================================
 * Drop-in replacement for the existing api.ts.
 *
 * CHANGES FROM ORIGINAL:
 *  1. enrollVoice() now accepts up to 3 blobs and POSTs them as
 *     audio / audio2 / audio3 — server averages the embeddings for a
 *     more stable voiceprint (fixes the ECAPA mismatch bug).
 *  2. payStart() now calls POST /wake/token first and passes the token
 *     to the server so it can pre-warm and log the wake event.
 *  3. payStart() handles HTTP 409 "ambiguous_contact" separately and
 *     exposes the candidates list to callers so UI can show a picker.
 *  4. All response types are updated to match the new server schemas
 *     (GateStatus[], WakeTokenResponse, etc.)
 *  5. Error extraction preserved exactly — normalizeError / extractSimilarity
 *     keep the same devLog behaviour your existing components rely on.
 *  6. Added enrollVerify() for the post-enrollment self-test screen.
 *  7. Added enrollmentStatus() for the onboarding check.
 */

import { getAudioBlobMetadata } from './audioRecorder';

export type ApiError = {
  message: string;
  status?: number;
  code?: string;           // e.g. "ambiguous_contact"
  candidates?: AmbiguousCandidate[];
};

export type AmbiguousCandidate = {
  name: string;
  upi_id: string;
};

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';
const API_PREFIX   = '/api/v1';
const IS_DEV       = import.meta.env.DEV;

function devLog(tag: string, payload: Record<string, unknown>): void {
  if (!IS_DEV) return;
  console.info(`[API][${tag}]`, payload);
}

// ── Response types (aligned with updated server schemas.py) ───────────────────

export type GateStatus = {
  name: string;
  passed: boolean;
  score?: number;
  detail?: string;
};

export type EnrollResponse = {
  user_id: string;
  status: 'enrolled' | 'updated';
  message: string;
  samples_used?: number;
  self_test_similarity?: number;
};

export type EnrollVerifyResponse = {
  user_id: string;
  similarity: number;
  passed: boolean;
  recommendation: string;
};

export type EnrollmentStatus = {
  user_id: string;
  enrolled: boolean;
  has_consent: boolean;
};

export type WakeTokenResponse = {
  user_id: string;
  token: string;
  expires_in: number;
  message: string;
};

export type PayStartResponse = {
  session_id: string;
  detected_lang: string;
  intent: {
    action: string;
    amount: number;
    recipient: string;
    lang: string;
    confidence: number;
  };
  gates: GateStatus[];
  gates_passed: string[];
  phrase: string;
  message: string;   // TTS text — speak this to the user
};

export type PayConfirmResponse = {
  success: boolean;
  tx_ref: string;
  amount: number;
  recipient: string;
  message: string;
  voice_hash?: string;
  block?: number;
};

export type PayDialogResponse = {
  session_id: string;
  state:
    | 'awaiting_payee'
    | 'awaiting_disambiguation'
    | 'awaiting_amount'
    | 'awaiting_phrase'
    | 'awaiting_confirmation'
    | 'completed'
    | 'cancelled';
  prompt: string;
  phrase?: string;
  candidates?: string[];
  recipient?: string;
  amount?: number;
  success?: boolean;
  tx_ref?: string;
};

type TxItem = {
  tx_ref: string;
  amount: number;
  recipient: string;
  language: string;
  timestamp: number;
  settled?: boolean;
};

export type TransactionsResponse = {
  user_id: string;
  transactions: TxItem[];
  count: number;
};

// kept for backward compat with existing components that import Contact
export type Contact = {
  name: string;
  id: string;
  initial: string;
  color: string;
  favorite: boolean;
};

// ── Internal helpers ──────────────────────────────────────────────────────────

function extractSimilarity(message: string): number | null {
  const match = message.match(/similarity\s*=\s*([0-9.]+)/i);
  if (!match) return null;
  const value = Number(match[1]);
  return Number.isFinite(value) ? value : null;
}

function normalizeError(error: unknown): ApiError {
  if (typeof error === 'object' && error !== null && 'message' in error) {
    return error as ApiError;
  }
  return { message: 'Unexpected error. Please try again.' };
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const url = `${API_BASE_URL}${path}`;
  devLog('REQUEST', {
    method: options?.method || 'GET',
    path,
    url,
    bodyType: options?.body instanceof FormData ? 'form-data' : typeof options?.body,
  });

  const response = await fetch(url, options);

  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    let code: string | undefined;
    let candidates: AmbiguousCandidate[] | undefined;
    let detailPayload: unknown = null;

    try {
      const payload = await response.json();
      detailPayload = payload;
      const detail = payload?.detail ?? payload;

      if (detail?.message)    message    = detail.message;
      else if (typeof detail === 'string') message = detail;

      if (detail?.error)      code       = detail.error;
      if (detail?.candidates) candidates = detail.candidates;
    } catch { /* no-op */ }

    const similarity = extractSimilarity(message);
    devLog('ERROR_RESPONSE', { path, status: response.status, message, detailPayload });
    if (similarity !== null) {
      devLog('VOICE_SIMILARITY', { path, similarityScore: similarity });
    }

    throw { status: response.status, message, code, candidates } satisfies ApiError;
  }

  const payload = (await response.json()) as T;
  devLog('RESPONSE', { path, status: response.status, ok: true });
  return payload;
}

async function logAudioMeta(label: string, blob: Blob): Promise<void> {
  if (!IS_DEV) return;
  try {
    const meta = await getAudioBlobMetadata(blob);
    devLog(label, { type: blob.type || 'audio/wav', ...meta });
  } catch { /* non-fatal */ }
}

// ── Enrollment ────────────────────────────────────────────────────────────────

/**
 * Enroll a user's voice.
 * Pass 1–3 blobs: server averages the embeddings for a more stable voiceprint.
 * On first enrollment set consentGiven = true.
 */
export async function enrollVoice(
  userId: string,
  consentGiven: boolean,
  audio1: Blob,
  audio2?: Blob,
  audio3?: Blob,
): Promise<EnrollResponse> {
  const form = new FormData();
  form.append('user_id', userId);
  form.append('consent_given', String(consentGiven));
  form.append('audio', audio1, 'enroll1.wav');
  if (audio2) form.append('audio2', audio2, 'enroll2.wav');
  if (audio3) form.append('audio3', audio3, 'enroll3.wav');

  devLog('ENROLL_PAYLOAD', { userId, consentGiven, samples: [audio1, audio2, audio3].filter(Boolean).length });
  await logAudioMeta('ENROLL_AUDIO_1', audio1);
  if (audio2) await logAudioMeta('ENROLL_AUDIO_2', audio2);
  if (audio3) await logAudioMeta('ENROLL_AUDIO_3', audio3);

  try {
    return await request<EnrollResponse>(`${API_PREFIX}/enroll`, { method: 'POST', body: form });
  } catch (error) {
    devLog('ENROLL_ERROR', { userId, error });
    throw normalizeError(error);
  }
}

/**
 * After enrollment, send one more sample to verify the voiceprint round-trips.
 * Returns similarity score — show a warning if passed = false.
 */
export async function enrollVerify(userId: string, audioBlob: Blob): Promise<EnrollVerifyResponse> {
  const form = new FormData();
  form.append('user_id', userId);
  form.append('audio', audioBlob, 'verify.wav');

  await logAudioMeta('ENROLL_VERIFY_AUDIO', audioBlob);

  try {
    return await request<EnrollVerifyResponse>(`${API_PREFIX}/enroll/verify`, { method: 'POST', body: form });
  } catch (error) {
    devLog('ENROLL_VERIFY_ERROR', { userId, error });
    throw normalizeError(error);
  }
}

/** Check whether a user is already enrolled (call on app load / login). */
export async function enrollmentStatus(userId: string): Promise<EnrollmentStatus> {
  try {
    return await request<EnrollmentStatus>(`${API_PREFIX}/enroll/${encodeURIComponent(userId)}/status`);
  } catch {
    return { user_id: userId, enrolled: false, has_consent: false };
  }
}

// ── Wake word ─────────────────────────────────────────────────────────────────

/**
 * Call this the moment "Hey VoicePay" is detected in the browser.
 * Returns a short-lived token (60 s) to pass into payStart().
 * Non-fatal on failure — payStart() works without the token too.
 */
export async function requestWakeToken(userId: string): Promise<WakeTokenResponse | null> {
  const form = new FormData();
  form.append('user_id', userId);
  devLog('WAKE_TOKEN', { userId });
  try {
    return await request<WakeTokenResponse>(`${API_PREFIX}/wake/token`, { method: 'POST', body: form });
  } catch (error) {
    devLog('WAKE_TOKEN_ERROR', { userId, error });
    return null;  // non-fatal
  }
}

// ── Payment flow ──────────────────────────────────────────────────────────────

/**
 * Step 1 — send the voice command audio.
 * Calls /wake/token automatically, then /pay/start.
 *
 * Throws ApiError with code = 'ambiguous_contact' and candidates[]
 * when multiple contacts match — caller should show a disambiguation UI.
 */
export async function payStart(
  userId: string,
  audioBlob: Blob,
  langHint?: 'en' | 'hi',
): Promise<PayStartResponse> {
  devLog('PAY_START_PAYLOAD', { userId, langHint });
  await logAudioMeta('PAY_START_AUDIO', audioBlob);

  // Get wake token (best-effort — non-fatal if server is warming up)
  const wakeResp = await requestWakeToken(userId);

  const form = new FormData();
  form.append('user_id', userId);
  form.append('audio', audioBlob, 'command.wav');
  if (wakeResp?.token) form.append('wake_token', wakeResp.token);
  if (langHint)        form.append('lang_hint', langHint);

  try {
    return await request<PayStartResponse>(`${API_PREFIX}/pay/start`, { method: 'POST', body: form });
  } catch (error) {
    devLog('PAY_START_ERROR', { userId, error });
    throw normalizeError(error);
  }
}

/**
 * Step 2 — send the phrase repeat audio to confirm and execute payment.
 */
export async function payConfirm(sessionId: string, audioBlob: Blob): Promise<PayConfirmResponse> {
  devLog('PAY_CONFIRM_PAYLOAD', { sessionId });
  await logAudioMeta('PAY_CONFIRM_AUDIO', audioBlob);

  const form = new FormData();
  form.append('session_id', sessionId);
  form.append('audio', audioBlob, 'phrase.wav');

  try {
    return await request<PayConfirmResponse>(`${API_PREFIX}/pay/confirm`, { method: 'POST', body: form });
  } catch (error) {
    devLog('PAY_CONFIRM_ERROR', { sessionId, error });
    throw normalizeError(error);
  }
}

/**
 * Start backend-driven dialog session.
 * Calls /wake/token first, then /pay/start to get initial prompt + session_id.
 */
export async function payDialogStart(
  userId: string,
  langHint?: 'en' | 'hi',
): Promise<PayStartResponse> {
  const wakeResp = await requestWakeToken(userId);
  const form = new FormData();
  form.append('user_id', userId);
  if (wakeResp?.token) form.append('wake_token', wakeResp.token);
  if (langHint) form.append('lang_hint', langHint);

  try {
    return await request<PayStartResponse>(`${API_PREFIX}/pay/start`, { method: 'POST', body: form });
  } catch (error) {
    devLog('PAY_DIALOG_START_ERROR', { userId, error });
    throw normalizeError(error);
  }
}

/**
 * Send one dialog turn (audio) to backend and get next prompt/state.
 */
export async function payDialogTurn(
  sessionId: string,
  audioBlob: Blob,
  langHint?: 'en' | 'hi',
): Promise<PayDialogResponse> {
  await logAudioMeta('PAY_DIALOG_TURN_AUDIO', audioBlob);
  const form = new FormData();
  form.append('session_id', sessionId);
  form.append('audio', audioBlob, 'dialog.wav');
  if (langHint) form.append('lang_hint', langHint);

  try {
    return await request<PayDialogResponse>(`${API_PREFIX}/pay/dialog`, { method: 'POST', body: form });
  } catch (error) {
    devLog('PAY_DIALOG_TURN_ERROR', { sessionId, error });
    throw normalizeError(error);
  }
}

// ── Transactions ──────────────────────────────────────────────────────────────

export async function getTransactions(userId: string): Promise<TransactionsResponse> {
  try {
    return await request<TransactionsResponse>(
      `${API_PREFIX}/transactions/${encodeURIComponent(userId)}`,
    );
  } catch {
    return { user_id: userId, count: 0, transactions: [] };
  }
}

// ── Contacts (mock — replace when backend endpoint is ready) ──────────────────

export async function getContacts(): Promise<Contact[]> {
  return Promise.resolve([
    { name: 'Sarah Miller', id: '@sarah_m',   initial: 'SM', color: 'bg-primary/20',   favorite: true  },
    { name: 'David Chen',   id: '@dchen_pay', initial: 'DC', color: 'bg-secondary/20', favorite: true  },
    { name: 'Aisha Khan',   id: '@aisha_k',   initial: 'AK', color: 'bg-tertiary/20',  favorite: false },
  ]);
}