'use client';

import { useEffect, useMemo, useRef, useState } from 'react';
import type { FormEvent, KeyboardEvent } from 'react';
import { useRouter } from 'next/navigation';
import {
  ArrowUp,
  Check,
  Copy,
  FileText,
  List,
  Plus,
  SignOut,
  Sparkle,
  Trash,
  UserCircle,
  X,
} from '@phosphor-icons/react';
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

function timeAgo(iso: string): string {
  if (!iso) {
    return '';
  }
  const stamp = new Date(iso).getTime();
  if (Number.isNaN(stamp)) {
    return '';
  }
  const seconds = Math.max(0, (Date.now() - stamp) / 1000);
  if (seconds < 60) return 'now';
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)}h`;
  return `${Math.floor(seconds / 86400)}d`;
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
  const [copiedId, setCopiedId] = useState<string | null>(null);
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
      {
        text: 'What length of PIN does a customer create when registering for a Konnect BB Account?',
        label: 'Product rules',
        icon: FileText,
      },
      {
        text: 'What must be true of the mobile number a customer provides when opening a Konnect BB Account?',
        label: 'Account access',
        icon: Sparkle,
      },
      {
        text: 'How much notice does HBL give before amending the Konnect terms and conditions?',
        label: 'Terms and changes',
        icon: FileText,
      },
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

  async function copyAnswer(message: Message) {
    try {
      await navigator.clipboard.writeText(message.content);
      setCopiedId(message.id);
      window.setTimeout(() => setCopiedId(null), 1600);
    } catch {
      // clipboard can be blocked; leave the button unchanged
    }
  }

  return (
    <div className="app-shell">
      <aside className={sidebarOpen ? 'sidebar sidebar-open' : 'sidebar'} aria-label="Chat history">
        <div className="sidebar-top">
          <a className="brand-lockup" href="/" onClick={(event) => { event.preventDefault(); newChat(); }}>
            <span className="brand-mark"><Sparkle size={17} weight="fill" /></span>
            <span className="brand-copy">
              <strong>Policy Desk</strong>
              <small>Bank RAG</small>
            </span>
          </a>
          <button className="icon-button sidebar-close" onClick={() => setSidebarOpen(false)} aria-label="Close sidebar">
            <X size={18} weight="bold" />
          </button>
        </div>

        <button className="new-chat" onClick={newChat}>
          <Plus size={17} weight="bold" />
          <span>New chat</span>
        </button>

        <div className="sidebar-label">Recent</div>
        <nav className="chat-list" aria-label="Chats">
          {chats.map((chat) => (
            <div key={chat.id} className={chat.id === chatId ? 'chat-row active' : 'chat-row'}>
              <button className="chat-link" onClick={() => { setSidebarOpen(false); router.push(`/c/${chat.id}`); }}>
                <span className="chat-title">{chat.title || 'New chat'}</span>
                <span className="chat-time">{timeAgo(chat.updated_at || chat.created_at)}</span>
              </button>
              <button className="chat-delete" onClick={() => removeChat(chat.id)} aria-label={`Delete ${chat.title}`}>
                <Trash size={15} />
              </button>
            </div>
          ))}
          {ready && chats.length === 0 ? (
            <p className="sidebar-empty">Your first question starts the history.</p>
          ) : null}
        </nav>

        <div className="account-card">
          <span className="account-avatar">
            {user ? user.email.slice(0, 1).toUpperCase() : <UserCircle size={18} weight="fill" />}
          </span>
          <div className="account-copy">
            <strong>{user ? 'Signed in' : 'Guest session'}</strong>
            <span title={user?.email}>{user ? user.email : 'Saved in this browser'}</span>
          </div>
          {user ? (
            <div className="account-tools">
              <a className="icon-button" href="/profile" aria-label="Profile"><UserCircle size={17} /></a>
              <button className="icon-button" onClick={logout} aria-label="Log out"><SignOut size={17} /></button>
            </div>
          ) : (
            <a className="account-button" href="/login">Log in</a>
          )}
        </div>
        {!user ? <a className="account-signup" href="/signup">Create an account to keep these chats</a> : null}
      </aside>

      {sidebarOpen ? <button className="scrim" onClick={() => setSidebarOpen(false)} aria-label="Close sidebar" /> : null}

      <main id="main" className="chat-main">
        <header className="chat-header">
          <button className="icon-button menu-button" onClick={() => setSidebarOpen(true)} aria-label="Open sidebar">
            <List size={20} />
          </button>
          <div className="header-title">
            <span className="header-kicker">Workspace</span>
            <h1>{title}</h1>
          </div>
          <span className={user ? 'mode-badge saved' : 'mode-badge'}>{user ? 'Saved' : 'Guest'}</span>
          <button className="icon-button new-chat-compact" onClick={newChat} aria-label="New chat">
            <Plus size={18} weight="bold" />
          </button>
        </header>

        <div className="messages">
          {isEmpty ? (
            <div className="empty-state">
              <div className="empty-intro">
                <span className="empty-mark"><Sparkle size={22} weight="fill" /></span>
                <h2>Ask the documents,<br />not the internet.</h2>
                <p className="empty-copy">
                  Every answer is drawn from the indexed policy text, with the page it came from.
                  When the text does not support an answer, the service says so instead of guessing.
                </p>
              </div>
              <div className="suggestions">
                {suggestions.map((suggestion) => (
                  <button key={suggestion.text} onClick={() => send(suggestion.text)}>
                    <span className="suggestion-icon"><suggestion.icon size={18} /></span>
                    <span className="suggestion-copy">
                      <strong>{suggestion.label}</strong>
                      <small>{suggestion.text}</small>
                    </span>
                    <ArrowUp className="suggestion-go" size={16} weight="bold" />
                  </button>
                ))}
              </div>
            </div>
          ) : null}

          {messages.map((message) => (
            <article key={message.id} className={`message ${message.role}`}>
              <div className="avatar" aria-hidden="true">
                {message.role === 'user' ? <UserCircle size={19} weight="fill" /> : <Sparkle size={17} weight="fill" />}
              </div>
              <div className="message-body">
                <div className="bubble">
                  <p>{message.content}</p>
                  {message.citations && message.citations.length > 0 ? (
                    <div className="source-list">
                      {message.citations.map((citation) => {
                        const label = (
                          <>
                            <FileText size={13} />
                            <span>{citation.title}</span>
                            <em>p.{citation.page}</em>
                          </>
                        );
                        return citation.url ? (
                          <a key={citation.chunk_id} className="source-chip" href={citation.url} target="_blank" rel="noreferrer">
                            {label}
                          </a>
                        ) : (
                          <span key={citation.chunk_id} className="source-chip">{label}</span>
                        );
                      })}
                    </div>
                  ) : null}
                </div>
                {message.role === 'assistant' ? (
                  <div className="answer-meta">
                    {message.timings ? (
                      <>
                        <span className="meta-pill">Total {Math.round(message.timings.total_ms)} ms</span>
                        <span className="meta-text">
                          LLM {message.timings.llm_ms == null ? 'n/a' : `${Math.round(message.timings.llm_ms)} ms`}
                          <span className="meta-sep">/</span>
                          Retrieval {message.timings.retrieval_ms == null ? 'n/a' : `${Math.round(message.timings.retrieval_ms)} ms`}
                        </span>
                      </>
                    ) : null}
                    <button className="copy-button" onClick={() => copyAnswer(message)} aria-label="Copy answer">
                      {copiedId === message.id ? <Check size={14} weight="bold" /> : <Copy size={14} />}
                      <span>{copiedId === message.id ? 'Copied' : 'Copy'}</span>
                    </button>
                  </div>
                ) : null}
              </div>
            </article>
          ))}

          {busy ? (
            <article className="message assistant">
              <div className="avatar" aria-hidden="true"><Sparkle size={17} weight="fill" /></div>
              <div className="message-body">
                <div className="bubble typing"><span /><span /><span /></div>
                <span className="typing-note">Reading the documents</span>
              </div>
            </article>
          ) : null}

          {error ? <div className="chat-error" role="alert">{error}</div> : null}
          <div ref={bottomRef} />
        </div>

        <form className="composer" onSubmit={onSubmit}>
          <div className="composer-field">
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
            <div className="composer-bar">
              <span className="composer-hint">Enter to send, Shift+Enter for a new line</span>
              <span className={input.length > 1800 ? 'composer-count near' : 'composer-count'}>{input.length}/2000</span>
            </div>
          </div>
          <button type="submit" className="send-button" disabled={busy || input.trim().length === 0} aria-label="Send">
            <ArrowUp size={19} weight="bold" />
          </button>
        </form>
        <p className="composer-note">
          {user
            ? 'Answers are grounded in the indexed documents and saved to your account.'
            : 'Guest chats stay in this browser. Log in to keep them across devices.'}
        </p>
      </main>
    </div>
  );
}
