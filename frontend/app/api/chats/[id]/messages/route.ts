import { getCurrentUser } from '../../../../../lib/auth';
import { appendMessage, countMessages, getChat, renameChat } from '../../../../../lib/chat';
import { askGatewayServer } from '../../../../../lib/gateway-server';
import { failure, json } from '../../../../../lib/http';

export const dynamic = 'force-dynamic';
export const maxDuration = 60;

export async function POST(request: Request, { params }: { params: { id: string } }) {
  const user = await getCurrentUser();
  if (!user) {
    return failure('Sign in first.', 401, 'UNAUTHENTICATED');
  }
  const chat = await getChat(user.id, params.id);
  if (!chat) {
    return failure('Chat not found.', 404, 'NOT_FOUND');
  }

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

  const userMessage = await appendMessage(params.id, 'user', question);
  const isFirst = (await countMessages(params.id)) === 1;
  if (isFirst) {
    await renameChat(user.id, params.id, question.slice(0, 72));
  }

  try {
    const answer = await askGatewayServer(question);
    const content =
      answer.answer ??
      'I could not answer that from the indexed documents. The service abstained instead of guessing.';
    const assistantMessage = await appendMessage(
      params.id,
      'assistant',
      content,
      answer.abstained ? null : answer.citations,
      answer.timings ?? null,
    );
    return json({
      user_message: userMessage,
      assistant_message: assistantMessage,
      abstained: answer.abstained,
      abstain_reason: answer.abstain_reason,
    });
  } catch (error) {
    const status = typeof error === 'object' && error && 'status' in error ? Number(error.status) : 502;
    const message =
      typeof error === 'object' && error && 'message' in error
        ? String(error.message)
        : 'The answer service failed.';
    return failure(message, status, 'UPSTREAM_FAILED');
  }
}
