export type CmsRole = 'user' | 'editor' | 'admin';

export type CmsSession = {
  accessToken: string;
  refreshToken?: string;
  expiresAt: number;
  role: CmsRole;
};

type CmsSessionState = { current: CmsSession | null };

const SESSION_EXPIRY_KEY = 'gootip-cms-session-expiry';
const hotData: { sessionState?: CmsSessionState } | undefined = import.meta.hot?.data;
const sessionState = hotData ? (hotData.sessionState ??= { current: null }) : { current: null };

export const getCmsSession = () => sessionState.current;

export const setCmsSession = (session: CmsSession) => {
  sessionState.current = session;
  if (session.role === 'user') return;

  try {
    sessionStorage.setItem(SESSION_EXPIRY_KEY, String(session.expiresAt));
  } catch {
    // Sign-in still works when browser storage is unavailable.
  }
};

export const takeCmsSessionExpiry = (includeExpired = false) => {
  try {
    const expiresAt = Number(sessionStorage.getItem(SESSION_EXPIRY_KEY));
    sessionStorage.removeItem(SESSION_EXPIRY_KEY);
    if (Number.isSafeInteger(expiresAt) && expiresAt > (includeExpired ? 0 : Date.now())) {
      return expiresAt;
    }
  } catch {
    // A new sign-in is required when browser storage is unavailable.
  }
  return null;
};

export const clearCmsSession = () => {
  sessionState.current = null;
  takeCmsSessionExpiry();
};
