export type CmsRole = 'user' | 'editor' | 'admin';

export type CmsSession = {
  accessToken: string;
  expiresAt: number;
  role: CmsRole;
};

let currentSession: CmsSession | null = null;

export const getCmsSession = () => currentSession;

export const setCmsSession = (session: CmsSession) => {
  currentSession = session;
};

export const clearCmsSession = () => {
  currentSession = null;
};
