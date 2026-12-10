import type { Metadata } from 'next';
import './globals.css';

export const metadata: Metadata = {
  title: 'Bank Policy RAG',
  description: 'Chat with the indexed banking policy documents, with citations and saved history.',
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <a className="skip-link" href="#main">
          Skip to main content
        </a>
        {children}
      </body>
    </html>
  );
}
