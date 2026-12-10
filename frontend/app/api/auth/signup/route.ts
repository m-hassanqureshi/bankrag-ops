import { randomUUID } from 'crypto';
import { createSession, hashPassword, normalizeEmail, validateCredentials } from '../../../../lib/auth';
import { dbQuery } from '../../../../lib/db';
import { failure, json } from '../../../../lib/http';

export const dynamic = 'force-dynamic';

export async function POST(request: Request) {
  let body: { email?: string; password?: string };
  try {
    body = await request.json();
  } catch {
    return failure('Send a JSON body.', 400);
  }
  const email = normalizeEmail(String(body.email ?? ''));
  const password = String(body.password ?? '');
  const invalid = validateCredentials(email, password);
  if (invalid) {
    return failure(invalid, 400);
  }

  const existing = await dbQuery('SELECT id FROM users WHERE email = $1 LIMIT 1', [email]);
  if (existing.length > 0) {
    return failure('An account with that email already exists.', 409, 'EMAIL_TAKEN');
  }

  const userId = randomUUID();
  try {
    await dbQuery('INSERT INTO users (id, email, password_hash) VALUES ($1, $2, $3)', [
      userId,
      email,
      await hashPassword(password),
    ]);
  } catch {
    return failure('An account with that email already exists.', 409, 'EMAIL_TAKEN');
  }

  await createSession(userId);
  return json({ user: { id: userId, email } }, 201);
}
