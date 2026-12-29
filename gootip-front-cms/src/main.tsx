import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter } from 'react-router';

import { discardLegacyCmsSessionExpiry } from '@/lib/cms-session';
import { initializeColorTheme } from '@/lib/color-theme';

import { App } from './app';

import './styles.css';

initializeColorTheme();
discardLegacyCmsSessionExpiry();

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </StrictMode>,
);
