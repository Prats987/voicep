/**
 * lib/flowStore.ts — VoicePay Global Flow State
 * ===============================================
 * Persists payment flow state across page navigations via localStorage.
 *
 * CHANGES FROM ORIGINAL:
 *  1. PaymentSessionState now includes gates[] (GateStatus[]) so the UI can
 *     show per-gate pass/fail detail after /pay/start.
 *  2. Added disambiguationCandidates — populated when server returns 409
 *     so the contact picker screen has data to render.
 *  3. Added wakeToken — stored after /wake/token so payStart() can
 *     attach it without re-fetching.
 *  4. Added enrollSamples counter — tracks how many samples were recorded
 *     during multi-sample enrollment so the UI can show progress.
 *  5. clearPaymentSession() helper — call this when navigating away from
 *     a failed payment so stale session_id can't accidentally be reused.
 */

import type { GateStatus, AmbiguousCandidate } from './api';

export type PaymentIntent = {
  action: string;
  amount: number;
  recipient: string;
  lang: string;
  confidence: number;
};

export type PaymentSessionState = {
  sessionId: string;
  phrase: string;
  message: string;       // TTS text — speak this to the user
  gatesPassed: string[];
  gates: GateStatus[];   // NEW: per-gate detail for UI
  intent: PaymentIntent;
  detectedLang: string;
};

export type PaymentResultState = {
  txRef: string;
  amount: number;
  recipient: string;
  message: string;
  voiceHash?: string;
  block?: number;
};

const STORAGE_KEY = 'voicepay-flow-state-v2';  // bumped to avoid stale v1 shape

type FlowState = {
  userId: string;
  language: 'en' | 'hi';
  consentGiven: boolean;
  enrollSamples: number;                              // how many samples recorded so far
  wakeToken?: string;                                 // short-lived token from /wake/token
  paymentSession?: PaymentSessionState;
  paymentResult?: PaymentResultState;
  disambiguationCandidates?: AmbiguousCandidate[];    // populated on 409 contact ambiguity
};

const defaultState: FlowState = {
  userId: 'user_001',
  language: 'en',
  consentGiven: false,
  enrollSamples: 0,
};

export function getFlowState(): FlowState {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return { ...defaultState };
    return { ...defaultState, ...JSON.parse(raw) };
  } catch {
    return { ...defaultState };
  }
}

export function updateFlowState(partial: Partial<FlowState>): FlowState {
  const next = { ...getFlowState(), ...partial };
  localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
  return next;
}

/** Clear only the payment session (not the whole state). Call on nav-away from failed payment. */
export function clearPaymentSession(): void {
  updateFlowState({
    paymentSession: undefined,
    wakeToken: undefined,
    disambiguationCandidates: undefined,
  });
}

/** Reset everything — call on logout. */
export function resetFlowState(): void {
  localStorage.removeItem(STORAGE_KEY);
}