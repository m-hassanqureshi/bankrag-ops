import { createSession, findUserByEmail, normalizeEmail } from '../../../../lib/auth';
import { verifyPassword } from '../../../../lib/auth';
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
  if (!email || !password) {
    return failure('Enter your email and password.', 400);
  }

  const user = await findUserByEmail(email);
  if (!user || !(await verifyPassword(password, user.password_hash))) {
    return failure('Wrong email or password.', 401, 'INVALID_CREDENTIALS');
  }

  await createSession(user.id);
  return json({ user: { id: user.id, email: user.email } });
}
