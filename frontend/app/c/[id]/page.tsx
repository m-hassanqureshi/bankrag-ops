import { notFound } from 'next/navigation';
import { getCurrentUser } from '../../../lib/auth';
import { getChat } from '../../../lib/chat';
import ChatClient from './ChatClient';

export const dynamic = 'force-dynamic';

export default async function ChatPage({ params }: { params: { id: string } }) {
  const user = await getCurrentUser();
  const chat = user ? await getChat(user.id, params.id) : null;
  if (user && !chat) {
    notFound();
  }
  return (
    <ChatClient
      key={params.id}
      chatId={params.id}
      user={user ? { id: user.id, email: user.email } : null}
      initialChat={chat ? { id: chat.id, title: chat.title, messages: chat.messages } : null}
    />
  );
}
