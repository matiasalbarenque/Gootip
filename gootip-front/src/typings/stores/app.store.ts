export type AuthStoreStates = {
  accessToken: string | null;
  userId: string | null;
  email: string | null;
  isAuthenticated: boolean;
  sessionExpired: boolean;
};

type AuthStoreActions = {
  setSession: (session: { accessToken: string; userId: string; email: string }) => void;
  clearSession: (reason?: 'expired') => void;
};

export type AuthStore = AuthStoreStates & AuthStoreActions;
