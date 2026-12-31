import { redirect } from 'next/navigation';
import AuthForm from '../../components/AuthForm';
import { getCurrentUser } from '../../lib/auth';

export const dynamic = 'force-dynamic';

export default async function SignupPage() {
  const user = await getCurrentUser();
  if (user) {
    redirect('/');
  }
  return (
    <main id="main" className="auth-page">
      <a className="auth-brand" href="/">Bank Policy RAG</a>
      <AuthForm mode="signup" />
    </main>
  );
}
