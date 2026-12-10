import type { ErrorEnvelope, QueryResponse } from './types';

// Public configuration only. The browser key is a rate limited identifier, not
// a secret (ADR-0014, FE-02).
export const GATEWAY_URL = (process.env.NEXT_PUBLIC_GATEWAY_URL ?? '').replace(/\/+$/, '');
export const GATEWAY_KEY = process.env.NEXT_PUBLIC_GATEWAY_KEY ?? '';

const DEFAULT_TIMEOUT_MS = 30000;

export function gatewayTimeoutMs(): number {
  const raw = process.env.NEXT_PUBLIC_GATEWAY_TIMEOUT_MS ?? '';
  const parsed = Number.parseInt(raw, 10);
  if (!Number.isFinite(parsed) || parsed <= 0) {
    return DEFAULT_TIMEOUT_MS;
  }
  return parsed;
}

export type GatewayResult =
  | { ok: true; data: QueryResponse }
  | { ok: false; status: number; message: string; requestId: string | null };

function messageFromErrorBody(status: number, body: unknown): string {
  if (body && typeof body === 'object' && 'error' in body) {
    const envelope = body as ErrorEnvelope;
    const error = envelope.error;
    if (error && typeof error.message === 'string' && error.message.length > 0) {
      return error.message;
    }
    if (error && typeof error.code === 'string' && error.code.length > 0) {
      return error.code;
    }
  }
  return `The gateway returned HTTP ${status}.`;
}

export async function askGateway(question: string): Promise<GatewayResult> {
  if (!GATEWAY_URL) {
    return {
      ok: false,
      status: 0,
      message: 'NEXT_PUBLIC_GATEWAY_URL is not configured.',
      requestId: null,
    };
  }

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), gatewayTimeoutMs());
  const headers: Record<string, string> = { 'Content-Type': 'application/json' };
  if (GATEWAY_KEY) {
    headers['X-API-Key'] = GATEWAY_KEY;
  }

  try {
    const response = await fetch(`${GATEWAY_URL}/v1/query`, {
      method: 'POST',
      headers,
      body: JSON.stringify({ question }),
      signal: controller.signal,
    });
    const text = await response.text();
    let body: unknown = null;
    if (text.length > 0) {
      try {
        body = JSON.parse(text);
      } catch {
        body = null;
      }
    }
    const requestId = response.headers.get('X-Request-ID');

    if (!response.ok) {
      return {
        ok: false,
        status: response.status,
        message: messageFromErrorBody(response.status, body),
        requestId,
      };
    }

    if (!body || typeof body !== 'object' || !('abstained' in body) || !('citations' in body)) {
      return {
        ok: false,
        status: response.status,
        message: 'The gateway response did not match the query contract.',
        requestId,
      };
    }

    return { ok: true, data: body as QueryResponse };
  } catch (error) {
    const aborted = error instanceof DOMException && error.name === 'AbortError';
    return {
      ok: false,
      status: 0,
      message: aborted
        ? 'The gateway did not answer before the client timeout.'
        : 'The gateway could not be reached from this browser.',
      requestId: null,
    };
  } finally {
    clearTimeout(timer);
  }
}
