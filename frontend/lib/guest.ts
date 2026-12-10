'use client';

import type { Citation, Timings } from './types';

export interface GuestMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  citations: Citation[] | null;
  timings: Timings | null;
  created_at: string;
}

export interface GuestChat {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
  messages: GuestMessage[];
}

const KEY = 'bankrag.guest.chats.v1';

function read(): Record<string, GuestChat> {
  if (typeof window === 'undefined') {
    return {};
  }
  try {
    const raw = window.localStorage.getItem(KEY);
    const parsed = raw ? JSON.parse(raw) : {};
    return parsed && typeof parsed === 'object' ? parsed : {};
  } catch {
    return {};
  }
}

function write(store: Record<string, GuestChat>): void {
  if (typeof window === 'undefined') {
    return;
  }
  try {
    window.localStorage.setItem(KEY, JSON.stringify(store));
  } catch {
    // storage full or disabled; chat still works in memory
  }
}

export function listGuestChats(): GuestChat[] {
  return Object.values(read()).sort((a, b) => b.updated_at.localeCompare(a.updated_at));
}

export function getGuestChat(id: string): GuestChat | null {
  return read()[id] ?? null;
}

export function newGuestChat(id: string): GuestChat {
  const now = new Date().toISOString();
  return { id, title: 'New chat', created_at: now, updated_at: now, messages: [] };
}

export function saveGuestChat(chat: GuestChat): void {
  const store = read();
  store[chat.id] = { ...chat, updated_at: new Date().toISOString() };
  write(store);
}

export function deleteGuestChat(id: string): void {
  const store = read();
  delete store[id];
  write(store);
}

export function guestMessageId(): string {
  if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) {
    return crypto.randomUUID();
  }
  return `m-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}
