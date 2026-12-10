import { askGatewayServer } from '../../../lib/gateway-server';
import { failure, json } from '../../../lib/http';

export const dynamic = 'force-dynamic';
export const maxDuration = 60;

export async function POST(request: Request) {
  let question = '';
  try {
    const body = await request.json();
    question = String(body?.question ?? '').trim();
  } catch {
    return failure('Send a JSON body.', 400);
  }
  if (!question) {
    return failure('Enter a question.', 400);
  }
  if (question.length > 2000) {
    return failure('Question is too long.', 400);
  }

  try {
    const answer = await askGatewayServer(question);
    return json(answer);
  } catch (error) {
    const status = typeof error === 'object' && error && 'status' in error ? Number(error.status) : 502;
    const message =
      typeof error === 'object' && error && 'message' in error
        ? String(error.message)
        : 'The answer service failed.';
    return failure(message, status, 'UPSTREAM_FAILED');
  }
}
