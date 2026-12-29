export type CmsRole = 'user' | 'editor' | 'admin';

export type CmsSession = {
  accessToken: string;
  expiresAt: number;
  role: CmsRole;
};

type CmsSessionState = { current: CmsSession | null };

const hotData: { sessionState?: CmsSessionState } | undefined = import.meta.hot?.data;
const sessionState = hotData ? (hotData.sessionState ??= { current: null }) : { current: null };

export const getCmsSession = () => sessionState.current;

export const setCmsSession = (session: CmsSession) => {
  sessionState.current = session;
};

export const discardLegacyCmsSessionExpiry = () => {
  try {
    sessionStorage.removeItem('gootip-cms-session-expiry');
  } catch {
    // Silent authorization can continue when browser storage is unavailable.
  }
};

export const clearCmsSession = () => {
  sessionState.current = null;
};
