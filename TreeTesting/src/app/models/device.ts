export const devices = { desktop: 'Компьютер', phone: 'Телефон', tablet: 'Планшет' };
export type Device = keyof typeof devices;

// A study sampling hint, independent of window width. Never use for authentication.
export function deviceKind(n: Navigator & {userAgentData?: {mobile: boolean}} = navigator): Device | 'unknown' {
  const ua = n.userAgent;
  if (/iPad|Tablet|Kindle|Silk/i.test(ua) || (/Macintosh/i.test(ua) && n.maxTouchPoints > 1)
      || (/Android/i.test(ua) && !/Mobile/i.test(ua))) return 'tablet';
  if (n.userAgentData?.mobile || /iPhone|iPod|Android.*Mobile|Windows Phone/i.test(ua)) return 'phone';
  return /Windows NT|Macintosh|CrOS|X11|Linux x86/i.test(ua) ? 'desktop' : 'unknown';
}
