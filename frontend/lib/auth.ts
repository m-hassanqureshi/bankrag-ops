import { createHash, randomBytes, randomUUID } from 'crypto';
import { cookies } from 'next/headers';
import bcrypt from 'bcryptjs';
import { dbQuery } from './db';
import { isDisposableEmail } from './disposable';

export const SESSION_COOKIE = 'bankrag_session';
const SESSION_DAYS = 30;

export interface User {
  id: string;
  email: string;
  created_at: string;
}

function hashToken(token: string): string {
  return createHash('sha256').update(token).digest('hex');
}

export function normalizeEmail(email: string): string {
  return email.trim().toLowerCase();
}

export function validateCredentials(email: string, password: string): string | null {
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) {
    return 'Enter a valid email address.';
  }
  if (isDisposableEmail(email)) {
    return 'Temporary email domains are not allowed. Use a real mailbox.';
  }
  if (password.length < 8) {
    return 'Password must be at least 8 characters.';
  }
  if (password.length > 200) {
    return 'Password is too long.';
  }
  return null;
}

export async function hashPassword(password: string): Promise<string> {
  return bcrypt.hash(password, 10);
}

export async function verifyPassword(password: string, hash: string): Promise<boolean> {
  return bcrypt.compare(password, hash);
}

export async function createSession(userId: string): Promise<void> {
  const token = randomBytes(32).toString('hex');
  const expires = new Date(Date.now() + SESSION_DAYS * 24 * 60 * 60 * 1000);
  await dbQuery(
    'INSERT INTO sessions (id, user_id, token_hash, expires_at) VALUES ($1, $2, $3, $4)',
    [randomUUID(), userId, hashToken(token), expires.toISOString()],
  );
  cookies().set(SESSION_COOKIE, token, {
    httpOnly: true,
    secure: process.env.NODE_ENV === 'production',
    sameSite: 'lax',
    path: '/',
    expires,
  });
}

export async function destroySession(): Promise<void> {
  const token = cookies().get(SESSION_COOKIE)?.value;
  if (token) {
    await dbQuery('DELETE FROM sessions WHERE token_hash = $1', [hashToken(token)]);
  }
  cookies().set(SESSION_COOKIE, '', { httpOnly: true, path: '/', maxAge: 0 });
}

export async function getCurrentUser(): Promise<User | null> {
  const token = cookies().get(SESSION_COOKIE)?.value;
  if (!token) {
    return null;
  }
  const rows = await dbQuery<User>(
    `SELECT u.id, u.email, u.created_at
       FROM sessions s
       JOIN users u ON u.id = s.user_id
      WHERE s.token_hash = $1 AND s.expires_at > now()
      LIMIT 1`,
    [hashToken(token)],
  );
  return rows[0] ?? null;
}

export async function findUserByEmail(email: string): Promise<(User & { password_hash: string }) | null> {
  const rows = await dbQuery<User & { password_hash: string }>(
    'SELECT id, email, password_hash, created_at FROM users WHERE email = $1 LIMIT 1',
    [normalizeEmail(email)],
  );
  return rows[0] ?? null;
}
