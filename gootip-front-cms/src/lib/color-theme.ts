type ColorTheme = 'light' | 'dark';

const preferenceKey = 'gootip-cms-color-theme';

const applyColorTheme = (theme: ColorTheme) => {
  document.documentElement.dataset.theme = theme;
  document
    .querySelector('meta[name="theme-color"]')
    ?.setAttribute('content', theme === 'dark' ? '#171717' : '#fafaf9');
};

export const initializeColorTheme = () => {
  let preference: string | null = null;
  try {
    preference = window.localStorage.getItem(preferenceKey);
  } catch {
    // The system preference also works when browser storage is unavailable.
  }

  const systemTheme = window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
  applyColorTheme(preference === 'light' || preference === 'dark' ? preference : systemTheme);
};

export const getColorTheme = (): ColorTheme =>
  document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light';

export const setColorTheme = (theme: ColorTheme) => {
  applyColorTheme(theme);
  try {
    window.localStorage.setItem(preferenceKey, theme);
  } catch {
    // The selected theme still applies to the current tab.
  }
};
