import { getCurrentUser } from '../../../lib/auth';
import { createChat, listChats } from '../../../lib/chat';
import { failure, json } from '../../../lib/http';

export const dynamic = 'force-dynamic';

export async function GET() {
  const user = await getCurrentUser();
  if (!user) {
    return failure('Sign in first.', 401, 'UNAUTHENTICATED');
  }
  return json({ chats: await listChats(user.id) });
}

export async function POST(request: Request) {
  const user = await getCurrentUser();
  if (!user) {
    return failure('Sign in first.', 401, 'UNAUTHENTICATED');
  }
  let title = 'New chat';
  try {
    const body = await request.json();
    if (typeof body?.title === 'string' && body.title.trim()) {
      title = body.title.trim();
    }
  } catch {
    // body is optional
  }
  return json({ chat: await createChat(user.id, title) }, 201);
}
