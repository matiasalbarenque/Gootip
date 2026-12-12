import { create } from 'zustand';
import { createJSONStorage, persist } from 'zustand/middleware';

import type { SessionStore } from '@/typings/stores/session.store';

const storageKey = 'session';

export const useSessionStore = create<SessionStore>()(
  persist(
    (set) => ({
      email: undefined,
      setEmail: (email) => set({ email }),
    }),
    {
      name: storageKey,
      storage: createJSONStorage(() => {
        const storage = window.localStorage;
        const legacySession = storage.getItem('auth');

        if (legacySession !== null && storage.getItem(storageKey) === null) {
          storage.setItem(storageKey, legacySession);
        }

        return storage;
      }),
      partialize: ({ email }) => ({ email }),
    },
  ),
);
