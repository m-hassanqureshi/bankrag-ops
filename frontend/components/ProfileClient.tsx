'use client';

import { useState } from 'react';
import type { FormEvent } from 'react';
import { useRouter } from 'next/navigation';

export default function ProfileClient({ email, createdAt }: { email: string; createdAt: string }) {
  const router = useRouter();
  const [current, setCurrent] = useState('');
  const [next, setNext] = useState('');
  const [confirm, setConfirm] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function changePassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setNotice(null);
    if (next !== confirm) {
      setError('The two new passwords do not match.');
      return;
    }
    setBusy(true);
    try {
      const response = await fetch('/api/auth/password', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ current_password: current, new_password: next }),
      });
      if (!response.ok) {
        const body = await response.json().catch(() => null);
        throw new Error(body?.error?.message ?? `Request failed with HTTP ${response.status}.`);
      }
      setCurrent('');
      setNext('');
      setConfirm('');
      setNotice('Password changed.');
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'The request failed.');
    } finally {
      setBusy(false);
    }
  }

  async function logout() {
    await fetch('/api/auth/logout', { method: 'POST' });
    router.push('/');
    router.refresh();
  }

  return (
    <div className="profile-card">
      <h1>Profile</h1>
      <dl className="profile-facts">
        <div><dt>Email</dt><dd>{email}</dd></div>
        <div><dt>Member since</dt><dd>{new Date(createdAt).toLocaleDateString()}</dd></div>
      </dl>

      <h2>Change password</h2>
      <p className="profile-note">Enter your current password to set a new one. No email step.</p>
      <form className="auth-form profile-form" onSubmit={changePassword}>
        <label>
          Current password
          <input type="password" value={current} onChange={(event) => setCurrent(event.target.value)} autoComplete="current-password" required />
        </label>
        <label>
          New password
          <input type="password" value={next} onChange={(event) => setNext(event.target.value)} autoComplete="new-password" minLength={8} required />
        </label>
        <label>
          Confirm new password
          <input type="password" value={confirm} onChange={(event) => setConfirm(event.target.value)} autoComplete="new-password" minLength={8} required />
        </label>
        {error ? <p className="auth-error" role="alert">{error}</p> : null}
        {notice ? <p className="auth-notice">{notice}</p> : null}
        <button type="submit" className="auth-submit" disabled={busy}>{busy ? 'Working' : 'Change password'}</button>
      </form>

      <div className="profile-actions">
        <a className="auth-submit secondary" href="/">Back to chats</a>
        <button className="auth-submit danger" onClick={logout}>Log out</button>
      </div>
    </div>
  );
}
