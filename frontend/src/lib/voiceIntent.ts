export function parseRecipient(text: string): string | null {
  const cleaned = text.toLowerCase().replace(/[^\w\s]/g, ' ').trim();
  if (!cleaned) return null;
  const tokens = cleaned.split(/\s+/).filter(Boolean);
  const stop = new Set(['send', 'to', 'rupees', 'rs', 'pay']);
  const meaningful = tokens.filter((t) => !stop.has(t));
  if (!meaningful.length) return null;
  return meaningful
    .slice(-2)
    .map((t) => t.charAt(0).toUpperCase() + t.slice(1))
    .join(' ');
}

export function parseAmount(text: string): number | null {
  const match = text.match(/\d+/);
  if (!match) return null;
  const value = Number(match[0]);
  if (!Number.isFinite(value) || value <= 0) return null;
  return value;
}

export function parseConfirmation(text: string): boolean | null {
  const t = text.toLowerCase();
  if (/\b(yes|haan|ha|confirm|ok|proceed)\b/.test(t)) return true;
  if (/\b(no|nah|cancel|stop)\b/.test(t)) return false;
  return null;
}
