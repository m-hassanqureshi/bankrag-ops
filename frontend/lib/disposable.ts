// Domains commonly used for throwaway inboxes. Matched exactly or as a
// subdomain. This is a deny list, not a guarantee; it blocks the usual tools.
const DISPOSABLE_DOMAINS = new Set([
  '10minutemail.com',
  '10minutemail.net',
  '20minutemail.com',
  'burnermail.io',
  'discard.email',
  'dispostable.com',
  'emailfake.com',
  'emailondeck.com',
  'fakeinbox.com',
  'generator.email',
  'getnada.com',
  'grr.la',
  'guerrillamail.biz',
  'guerrillamail.com',
  'guerrillamail.info',
  'guerrillamail.net',
  'guerrillamail.org',
  'inboxkitten.com',
  'mailcatch.com',
  'maildrop.cc',
  'mailinator.com',
  'mailnesia.com',
  'mailpoof.com',
  'mailsac.com',
  'mail7.io',
  'mintemail.com',
  'moakt.com',
  'mytemp.email',
  'sharklasers.com',
  'spam4.me',
  'spamgourmet.com',
  'temp-mail.io',
  'temp-mail.org',
  'tempail.com',
  'tempmail.com',
  'tempmailo.com',
  'tempr.email',
  'throwawaymail.com',
  'trashmail.com',
  'yopmail.com',
  'yopmail.fr',
  'yopmail.net',
  'mail.tm',
  'mail.gw',
]);

const SUSPICIOUS_LABELS = ['tempmail', 'temp-mail', 'throwaway', 'trashmail', 'fakeinbox', 'mailinator'];

export function isDisposableEmail(email: string): boolean {
  const domain = email.trim().toLowerCase().split('@')[1] ?? '';
  if (!domain) {
    return false;
  }
  if (DISPOSABLE_DOMAINS.has(domain)) {
    return true;
  }
  for (const blocked of DISPOSABLE_DOMAINS) {
    if (domain.endsWith(`.${blocked}`)) {
      return true;
    }
  }
  return SUSPICIOUS_LABELS.some((label) => domain.includes(label));
}
