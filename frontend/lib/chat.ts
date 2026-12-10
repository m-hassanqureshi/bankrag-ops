import { randomUUID } from 'crypto';
import { dbQuery } from './db';
import type { Citation, Timings } from './types';

export interface ChatSummary {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  citations: Citation[] | null;
  timings: Timings | null;
  created_at: string;
}

export interface ChatDetail extends ChatSummary {
  messages: ChatMessage[];
}

export async function listChats(userId: string): Promise<ChatSummary[]> {
  return dbQuery<ChatSummary>(
    `SELECT id, title, created_at, updated_at
       FROM chats WHERE user_id = $1
      ORDER BY updated_at DESC
      LIMIT 200`,
    [userId],
  );
}

export async function createChat(userId: string, title = 'New chat'): Promise<ChatSummary> {
  const rows = await dbQuery<ChatSummary>(
    `INSERT INTO chats (id, user_id, title)
     VALUES ($1, $2, $3)
     RETURNING id, title, created_at, updated_at`,
    [randomUUID(), userId, title.slice(0, 120)],
  );
  return rows[0];
}

export async function getChat(userId: string, chatId: string): Promise<ChatDetail | null> {
  const chats = await dbQuery<ChatSummary>(
    'SELECT id, title, created_at, updated_at FROM chats WHERE id = $1 AND user_id = $2 LIMIT 1',
    [chatId, userId],
  );
  if (!chats[0]) {
    return null;
  }
  const messages = await dbQuery<ChatMessage>(
    `SELECT id, role, content, citations, timings, created_at
       FROM messages WHERE chat_id = $1 ORDER BY created_at ASC`,
    [chatId],
  );
  return { ...chats[0], messages };
}

export async function deleteChat(userId: string, chatId: string): Promise<boolean> {
  const rows = await dbQuery<{ id: string }>(
    'DELETE FROM chats WHERE id = $1 AND user_id = $2 RETURNING id',
    [chatId, userId],
  );
  return rows.length > 0;
}

export async function renameChat(userId: string, chatId: string, title: string): Promise<ChatSummary | null> {
  const rows = await dbQuery<ChatSummary>(
    `UPDATE chats SET title = $3, updated_at = now()
      WHERE id = $1 AND user_id = $2
      RETURNING id, title, created_at, updated_at`,
    [chatId, userId, title.trim().slice(0, 120) || 'New chat'],
  );
  return rows[0] ?? null;
}

export async function appendMessage(
  chatId: string,
  role: 'user' | 'assistant',
  content: string,
  citations: Citation[] | null = null,
  timings: Timings | null = null,
): Promise<ChatMessage> {
  const rows = await dbQuery<ChatMessage>(
    `INSERT INTO messages (id, chat_id, role, content, citations, timings)
     VALUES ($1, $2, $3, $4, $5, $6)
     RETURNING id, role, content, citations, timings, created_at`,
    [randomUUID(), chatId, role, content, citations ? JSON.stringify(citations) : null, timings ? JSON.stringify(timings) : null],
  );
  await dbQuery('UPDATE chats SET updated_at = now() WHERE id = $1', [chatId]);
  return rows[0];
}

export async function countMessages(chatId: string): Promise<number> {
  const rows = await dbQuery<{ count: string }>(
    'SELECT count(*)::text AS count FROM messages WHERE chat_id = $1',
    [chatId],
  );
  return Number.parseInt(rows[0]?.count ?? '0', 10);
}
