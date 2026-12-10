import { redirect } from 'next/navigation';
import ProfileClient from '../../components/ProfileClient';
import { getCurrentUser } from '../../lib/auth';

export const dynamic = 'force-dynamic';

export default async function ProfilePage() {
  const user = await getCurrentUser();
  if (!user) {
    redirect('/login');
  }
  return (
    <main id="main" className="auth-page">
      <a className="auth-brand" href="/">Bank Policy RAG</a>
      <ProfileClient email={user.email} createdAt={user.created_at} />
    </main>
  );
}
