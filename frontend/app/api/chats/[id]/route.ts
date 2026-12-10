import { getCurrentUser } from '../../../../lib/auth';
import { deleteChat, getChat, renameChat } from '../../../../lib/chat';
import { failure, json } from '../../../../lib/http';

export const dynamic = 'force-dynamic';

export async function GET(_request: Request, { params }: { params: { id: string } }) {
  const user = await getCurrentUser();
  if (!user) {
    return failure('Sign in first.', 401, 'UNAUTHENTICATED');
  }
  const chat = await getChat(user.id, params.id);
  if (!chat) {
    return failure('Chat not found.', 404, 'NOT_FOUND');
  }
  return json({ chat });
}

export async function PATCH(request: Request, { params }: { params: { id: string } }) {
  const user = await getCurrentUser();
  if (!user) {
    return failure('Sign in first.', 401, 'UNAUTHENTICATED');
  }
  let title = '';
  try {
    const body = await request.json();
    title = String(body?.title ?? '');
  } catch {
    return failure('Send a JSON body.', 400);
  }
  if (!title.trim()) {
    return failure('Title cannot be empty.', 400);
  }
  const chat = await renameChat(user.id, params.id, title);
  if (!chat) {
    return failure('Chat not found.', 404, 'NOT_FOUND');
  }
  return json({ chat });
}

export async function DELETE(_request: Request, { params }: { params: { id: string } }) {
  const user = await getCurrentUser();
  if (!user) {
    return failure('Sign in first.', 401, 'UNAUTHENTICATED');
  }
  const removed = await deleteChat(user.id, params.id);
  if (!removed) {
    return failure('Chat not found.', 404, 'NOT_FOUND');
  }
  return json({ ok: true });
}
