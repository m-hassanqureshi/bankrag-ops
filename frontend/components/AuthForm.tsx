'use client';

import { useState } from 'react';
import type { FormEvent } from 'react';
import { useRouter } from 'next/navigation';

export default function AuthForm({ mode }: { mode: 'login' | 'signup' }) {
  const router = useRouter();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const isSignup = mode === 'signup';

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    if (isSignup && password !== confirm) {
      setError('The two passwords do not match.');
      return;
    }
    setBusy(true);
    try {
      const response = await fetch(`/api/auth/${isSignup ? 'signup' : 'login'}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, password }),
      });
      if (!response.ok) {
        const body = await response.json().catch(() => null);
        throw new Error(body?.error?.message ?? `Request failed with HTTP ${response.status}.`);
      }
      router.push('/');
      router.refresh();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'The request failed.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="auth-form" onSubmit={onSubmit}>
      <h1>{isSignup ? 'Create an account' : 'Welcome back'}</h1>
      <p className="auth-lede">
        {isSignup
          ? 'Your chats are saved to this account. Temporary email domains are rejected.'
          : 'Sign in to reach chats saved to your account.'}
      </p>
      <label>
        Email
        <input
          type="email"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          autoComplete="email"
          required
          disabled={busy}
        />
      </label>
      <label>
        Password
        <input
          type="password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          autoComplete={isSignup ? 'new-password' : 'current-password'}
          minLength={8}
          required
          disabled={busy}
        />
      </label>
      {isSignup ? (
        <label>
          Confirm password
          <input
            type="password"
            value={confirm}
            onChange={(event) => setConfirm(event.target.value)}
            autoComplete="new-password"
            minLength={8}
            required
            disabled={busy}
          />
        </label>
      ) : null}
      {error ? <p className="auth-error" role="alert">{error}</p> : null}
      <button type="submit" className="auth-submit" disabled={busy}>
        {busy ? 'Working' : isSignup ? 'Create account' : 'Log in'}
      </button>
      <p className="auth-switch">
        {isSignup ? (
          <>Already have an account? <a href="/login">Log in</a></>
        ) : (
          <>New here? <a href="/signup">Create an account</a></>
        )}
      </p>
      <p className="auth-switch"><a href="/">Continue as guest</a></p>
    </form>
  );
}
