'use client';

import { useEffect, useMemo, useRef, useState } from 'react';
import type { FormEvent, KeyboardEvent } from 'react';
import { useRouter } from 'next/navigation';
import type { ChatMessage, ChatSummary } from '../../../lib/chat';
import type { QueryResponse, Timings } from '../../../lib/types';
import {
  deleteGuestChat,
  getGuestChat,
  guestMessageId,
  listGuestChats,
  newGuestChat,
  saveGuestChat,
  type GuestChat,
  type GuestMessage,
} from '../../../lib/guest';

interface Props {
  chatId: string;
  user: { id: string; email: string } | null;
  initialChat: { id: string; title: string; messages: ChatMessage[] } | null;
}

interface Message {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  citations: GuestMessage['citations'];
  timings: Timings | null;
  created_at: string;
}

function textOf(error: unknown): string {
  if (error && typeof error === 'object' && 'error' in error) {
    const body = error as { error?: { message?: string } };
    return body.error?.message ?? 'The request failed.';
  }
  return error instanceof Error ? error.message : 'The request failed.';
}

function timingRows(timings: Timings): Array<[string, number | null]> {
  return [
    ['Retrieval', timings.retrieval_ms ?? timings.embed_ms ?? null],
    ['Prompt', timings.prompt_ms],
    ['LLM', timings.llm_ms],
    ['Total', timings.total_ms],
  ];
}

async function readError(response: Response): Promise<string> {
  try {
    const body = await response.json();
    return body?.error?.message ?? `Request failed with HTTP ${response.status}.`;
  } catch {
    return `Request failed with HTTP ${response.status}.`;
  }
}

export default function ChatClient({ chatId, user, initialChat }: Props) {
  const router = useRouter();
  const [messages, setMessages] = useState<Message[]>(initialChat?.messages ?? []);
  const [title, setTitle] = useState(initialChat?.title ?? 'New chat');
  const [chats, setChats] = useState<ChatSummary[]>(
    initialChat ? [{ ...initialChat, created_at: '', updated_at: '' }] : [],
  );
  const [input, setInput] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [ready, setReady] = useState(Boolean(user) || Boolean(initialChat));
  const bottomRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      if (user) {
        try {
          const response = await fetch('/api/chats', { cache: 'no-store' });
          if (response.ok) {
            const body = await response.json();
            if (!cancelled) {
              setChats(body.chats ?? []);
            }
          }
        } catch {
          // sidebar stays with the current chat
        }
        setReady(true);
        return;
      }
      let chat = getGuestChat(chatId);
      if (!chat) {
        chat = newGuestChat(chatId);
        saveGuestChat(chat);
      }
      if (!cancelled) {
        setMessages(chat.messages);
        setTitle(chat.title);
        setChats(listGuestChats().map(toSummary));
        setReady(true);
      }
    }
    load();
    return () => {
      cancelled = true;
    };
  }, [chatId, user]);

  useEffect(() => {
    if (typeof window !== 'undefined' && window.location.pathname === '/') {
      window.history.replaceState(null, '', `/c/${chatId}`);
    }
  }, [chatId]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [messages, busy]);

  const isEmpty = messages.length === 0;

  const suggestions = useMemo(
    () => [
      'What length of PIN does a Konnect customer create?',
      'What does the HBL addendum waive?',
      'What are the late payment charges?',
    ],
    [],
  );

  function toSummary(chat: GuestChat): ChatSummary {
    return { id: chat.id, title: chat.title, created_at: chat.created_at, updated_at: chat.updated_at };
  }

  function persistGuest(nextMessages: Message[], nextTitle: string) {
    const chat = getGuestChat(chatId) ?? newGuestChat(chatId);
    saveGuestChat({ ...chat, title: nextTitle, messages: nextMessages });
    setChats(listGuestChats().map(toSummary));
  }

  async function send(question: string) {
    const trimmed = question.trim();
    if (!trimmed || busy) {
      return;
    }
    setBusy(true);
    setError(null);
    setInput('');
    const optimistic: Message = {
      id: guestMessageId(),
      role: 'user',
      content: trimmed,
      citations: null,
      timings: null,
      created_at: new Date().toISOString(),
    };
    const first = messages.length === 0;
    const nextTitle = first ? trimmed.slice(0, 72) : title;
    setMessages((current) => [...current, optimistic]);
    if (first) {
      setTitle(nextTitle);
    }

    try {
      if (user) {
        const response = await fetch(`/api/chats/${chatId}/messages`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ question: trimmed }),
        });
        if (!response.ok) {
          throw new Error(await readError(response));
        }
        const body = await response.json();
        setMessages((current) => [
          ...current.filter((message) => message.id !== optimistic.id),
          body.user_message,
          body.assistant_message,
        ]);
        setChats((current) =>
          current.map((chat) => (chat.id === chatId ? { ...chat, title: nextTitle } : chat)),
        );
      } else {
        const response = await fetch('/api/query', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ question: trimmed }),
        });
        if (!response.ok) {
          throw new Error(await readError(response));
        }
        const answer: QueryResponse = await response.json();
        const assistant: Message = {
          id: guestMessageId(),
          role: 'assistant',
          content:
            answer.answer ??
            'I could not answer that from the indexed documents. The service abstained instead of guessing.',
          citations: answer.abstained ? null : answer.citations,
          timings: answer.timings ?? null,
          created_at: new Date().toISOString(),
        };
        const nextMessages = [...messages, optimistic, assistant];
        setMessages(nextMessages);
        persistGuest(nextMessages, nextTitle);
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'The request failed.');
    } finally {
      setBusy(false);
      textareaRef.current?.focus();
    }
  }

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    send(input);
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      send(input);
    }
  }

  async function newChat() {
    setSidebarOpen(false);
    if (user) {
      const response = await fetch('/api/chats', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
      if (!response.ok) {
        setError(await readError(response));
        return;
      }
      const body = await response.json();
      router.push(`/c/${body.chat.id}`);
      return;
    }
    const id = guestMessageId();
    saveGuestChat(newGuestChat(id));
    router.push(`/c/${id}`);
  }

  async function removeChat(id: string) {
    if (!window.confirm('Delete this chat?')) {
      return;
    }
    if (user) {
      const response = await fetch(`/api/chats/${id}`, { method: 'DELETE' });
      if (!response.ok) {
        setError(await readError(response));
        return;
      }
      setChats((current) => current.filter((chat) => chat.id !== id));
      if (id === chatId) {
        router.push('/');
      }
      return;
    }
    deleteGuestChat(id);
    setChats(listGuestChats().map(toSummary));
    if (id === chatId) {
      router.push('/');
    }
  }

  async function logout() {
    await fetch('/api/auth/logout', { method: 'POST' });
    router.push('/');
    router.refresh();
  }

  return (
    <div className="app-shell">
      <aside className={sidebarOpen ? 'sidebar sidebar-open' : 'sidebar'} aria-label="Chat history">
        <div className="sidebar-top">
          <span className="brand">Bank Policy RAG</span>
          <button className="icon-button sidebar-close" onClick={() => setSidebarOpen(false)} aria-label="Close sidebar">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" /></svg>
          </button>
        </div>
        <button className="new-chat" onClick={newChat}>
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14" /></svg>
          New chat
        </button>
        <nav className="chat-list">
          {chats.map((chat) => (
            <div key={chat.id} className={chat.id === chatId ? 'chat-row active' : 'chat-row'}>
              <button className="chat-link" onClick={() => { setSidebarOpen(false); router.push(`/c/${chat.id}`); }}>
                <span className="chat-title">{chat.title || 'New chat'}</span>
              </button>
              <button className="chat-delete" onClick={() => removeChat(chat.id)} aria-label={`Delete ${chat.title}`}>
                <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M9 7V5h6v2M7 7l1 13h8l1-13" /></svg>
              </button>
            </div>
          ))}
          {ready && chats.length === 0 ? <p className="sidebar-empty">No chats yet.</p> : null}
        </nav>
        <div className="account">
          {user ? (
            <>
              <p className="account-email" title={user.email}>{user.email}</p>
              <div className="account-actions">
                <a className="account-link" href="/profile">Profile</a>
                <button className="account-link" onClick={logout}>Log out</button>
              </div>
            </>
          ) : (
            <>
              <p className="guest-note">Guest mode. Chats stay in this browser.</p>
              <div className="account-actions">
                <a className="account-button" href="/login">Log in</a>
                <a className="account-link" href="/signup">Sign up</a>
              </div>
            </>
          )}
        </div>
      </aside>

      {sidebarOpen ? <button className="scrim" onClick={() => setSidebarOpen(false)} aria-label="Close sidebar" /> : null}

      <main id="main" className="chat-main">
        <header className="chat-header">
          <button className="icon-button menu-button" onClick={() => setSidebarOpen(true)} aria-label="Open sidebar">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16" /></svg>
          </button>
          <h1>{title}</h1>
          <span className={user ? 'mode-badge saved' : 'mode-badge'}>{user ? 'Saved' : 'Guest'}</span>
        </header>

        <div className="messages">
          {isEmpty ? (
            <div className="empty-state">
              <h2>Ask the policy documents</h2>
              <p>Answers cite the indexed bank documents. The service abstains when the text does not support an answer.</p>
              <div className="suggestions">
                {suggestions.map((suggestion) => (
                  <button key={suggestion} onClick={() => send(suggestion)}>{suggestion}</button>
                ))}
              </div>
            </div>
          ) : null}

          {messages.map((message) => (
            <article key={message.id} className={`message ${message.role}`}>
              <div className="avatar" aria-hidden="true">{message.role === 'user' ? 'You' : 'RAG'}</div>
              <div className="bubble">
                <p>{message.content}</p>
                {message.citations && message.citations.length > 0 ? (
                  <details className="sources">
                    <summary>{message.citations.length} sources</summary>
                    <ol>
                      {message.citations.map((citation) => (
                        <li key={citation.chunk_id}>
                          <span>{citation.title}</span>
                          <span className="source-meta">page {citation.page}{citation.section ? `, ${citation.section}` : ''}</span>
                          {citation.url ? <a href={citation.url} target="_blank" rel="noreferrer">Open</a> : null}
                        </li>
                      ))}
                    </ol>
                  </details>
                ) : null}
                {message.role === 'assistant' && message.timings ? (
                  <details className="timing-details">
                    <summary>{Math.round(message.timings.total_ms)} ms</summary>
                    <ul>
                      {timingRows(message.timings).map(([label, value]) => (
                        <li key={label}>
                          <span>{label}</span>
                          <span>{typeof value === 'number' ? `${Math.round(value)} ms` : 'n/a'}</span>
                        </li>
                      ))}
                    </ul>
                  </details>
                ) : null}
              </div>
            </article>
          ))}

          {busy ? (
            <article className="message assistant">
              <div className="avatar" aria-hidden="true">RAG</div>
              <div className="bubble typing"><span /><span /><span /></div>
            </article>
          ) : null}

          {error ? <div className="chat-error" role="alert">{error}</div> : null}
          <div ref={bottomRef} />
        </div>

        <form className="composer" onSubmit={onSubmit}>
          <textarea
            ref={textareaRef}
            value={input}
            onChange={(event) => setInput(event.target.value)}
            onKeyDown={onKeyDown}
            rows={1}
            maxLength={2000}
            placeholder="Ask about the indexed bank documents"
            aria-label="Message"
            disabled={busy}
          />
          <button type="submit" className="send-button" disabled={busy || input.trim().length === 0} aria-label="Send">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 19V5M5 12l7-7 7 7" /></svg>
          </button>
        </form>
        <p className="composer-note">
          {user ? 'Chats are saved to your account.' : 'Chats are saved in this browser only. Log in to keep them.'}
        </p>
      </main>
    </div>
  );
}
