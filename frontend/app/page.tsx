import { randomUUID } from 'crypto';
import { getCurrentUser } from '../lib/auth';
import { createChat } from '../lib/chat';
import ChatClient from './c/[id]/ChatClient';

export const dynamic = 'force-dynamic';

export default async function Page() {
  const user = await getCurrentUser();
  if (user) {
    const chat = await createChat(user.id);
    return (
      <ChatClient
        chatId={chat.id}
        user={{ id: user.id, email: user.email }}
        initialChat={{ id: chat.id, title: chat.title, messages: [] }}
      />
    );
  }
  const id = randomUUID();
  return <ChatClient chatId={id} user={null} initialChat={null} />;
}
