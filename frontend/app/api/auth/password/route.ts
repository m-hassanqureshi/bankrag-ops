import { getCurrentUser, hashPassword, verifyPassword, validateCredentials } from '../../../../lib/auth';
import { dbQuery } from '../../../../lib/db';
import { failure, json } from '../../../../lib/http';

export const dynamic = 'force-dynamic';

export async function POST(request: Request) {
  const user = await getCurrentUser();
  if (!user) {
    return failure('Sign in first.', 401, 'UNAUTHENTICATED');
  }
  let body: { current_password?: string; new_password?: string };
  try {
    body = await request.json();
  } catch {
    return failure('Send a JSON body.', 400);
  }
  const current = String(body.current_password ?? '');
  const next = String(body.new_password ?? '');
  if (!current || !next) {
    return failure('Enter your current password and the new one.', 400);
  }

  const rows = await dbQuery<{ password_hash: string }>(
    'SELECT password_hash FROM users WHERE id = $1 LIMIT 1',
    [user.id],
  );
  if (!rows[0] || !(await verifyPassword(current, rows[0].password_hash))) {
    return failure('The current password is wrong.', 403, 'WRONG_PASSWORD');
  }
  const invalid = validateCredentials(user.email, next);
  if (invalid) {
    return failure(invalid, 400);
  }
  if (await verifyPassword(next, rows[0].password_hash)) {
    return failure('Choose a password different from the current one.', 400);
  }

  await dbQuery('UPDATE users SET password_hash = $2 WHERE id = $1', [user.id, await hashPassword(next)]);
  return json({ ok: true });
}
