import type { QueryResponse } from './types';

const GATEWAY_URL = (process.env.GATEWAY_URL ?? 'http://gateway:8080').replace(/\/+$/, '');
const GATEWAY_KEY = process.env.GATEWAY_API_KEY ?? '';
const TIMEOUT_MS = Number.parseInt(process.env.GATEWAY_TIMEOUT_MS ?? '60000', 10);

export interface GatewayFailure {
  status: number;
  message: string;
}

export async function askGatewayServer(question: string): Promise<QueryResponse> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
  try {
    const response = await fetch(`${GATEWAY_URL}/v1/query`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(GATEWAY_KEY ? { 'X-API-Key': GATEWAY_KEY } : {}),
      },
      body: JSON.stringify({ question }),
      signal: controller.signal,
      cache: 'no-store',
    });
    const text = await response.text();
    let body: unknown = null;
    if (text) {
      try {
        body = JSON.parse(text);
      } catch {
        body = null;
      }
    }
    if (!response.ok) {
      const message =
        body && typeof body === 'object' && 'error' in body
          ? String((body as { error?: { message?: string } }).error?.message ?? '')
          : '';
      const failure: GatewayFailure = {
        status: response.status,
        message: message || `The answer service returned HTTP ${response.status}.`,
      };
      throw Object.assign(new Error(failure.message), failure);
    }
    if (!body || typeof body !== 'object' || !('abstained' in body) || !('citations' in body)) {
      throw Object.assign(new Error('The answer service returned an unexpected response.'), {
        status: 502,
        message: 'The answer service returned an unexpected response.',
      });
    }
    return body as QueryResponse;
  } catch (error) {
    if (error instanceof Error && 'status' in error) {
      throw error;
    }
    const aborted = error instanceof DOMException && error.name === 'AbortError';
    throw Object.assign(
      new Error(aborted ? 'The answer service timed out.' : 'The answer service could not be reached.'),
      { status: 504, message: aborted ? 'The answer service timed out.' : 'The answer service could not be reached.' },
    );
  } finally {
    clearTimeout(timer);
  }
}
