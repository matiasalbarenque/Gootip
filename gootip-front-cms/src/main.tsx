import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter } from 'react-router';

import { beginCmsSessionRestore } from '@/lib/cms-oauth';
import { initializeColorTheme } from '@/lib/color-theme';

import { App } from './app';

import './styles.css';

initializeColorTheme();

void beginCmsSessionRestore()
  .catch(() => false)
  .then((isRedirecting) => {
    if (isRedirecting) return;
    createRoot(document.getElementById('root')!).render(
      <StrictMode>
        <BrowserRouter>
          <App />
        </BrowserRouter>
      </StrictMode>,
    );
  });
