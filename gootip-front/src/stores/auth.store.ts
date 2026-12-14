import { create } from 'zustand';

import type { AuthStore, AuthStoreStates } from '@/typings/stores/app.store';

const initialState: AuthStoreStates = {
  accessToken: null,
  userId: null,
  email: null,
  isAuthenticated: false,
  sessionExpired: false,
};

export const useAuthStore = create<AuthStore>((set) => ({
  ...initialState,
  setSession: (session) => set({ ...session, isAuthenticated: true, sessionExpired: false }),
  clearSession: (reason) => set({ ...initialState, sessionExpired: reason === 'expired' }),
}));
