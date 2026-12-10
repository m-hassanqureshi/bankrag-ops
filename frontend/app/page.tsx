import { randomUUID } from 'crypto';
import { redirect } from 'next/navigation';
import { getCurrentUser } from '../lib/auth';
import { createChat } from '../lib/chat';

export const dynamic = 'force-dynamic';

export default async function Page() {
  const user = await getCurrentUser();
  if (user) {
    const chat = await createChat(user.id);
    redirect(`/c/${chat.id}`);
  }
  redirect(`/c/${randomUUID()}`);
}
