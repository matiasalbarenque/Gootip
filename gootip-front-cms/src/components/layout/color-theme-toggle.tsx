import { Moon, Sun } from 'lucide-react';
import { useState } from 'react';

import type { ColorThemeToggleProps } from '@/typings/components/layout/color-theme-toggle';
import { Button } from '@/components/ui/button';
import { getColorTheme, setColorTheme } from '@/lib/color-theme';

export const ColorThemeToggle = (props: ColorThemeToggleProps) => {
  const { className, iconClassName } = props;
  const [theme, setTheme] = useState(getColorTheme);
  const darkMode = theme === 'dark';
  const Icon = darkMode ? Sun : Moon;

  const toggleTheme = () => {
    const nextTheme = darkMode ? 'light' : 'dark';
    setColorTheme(nextTheme);
    setTheme(nextTheme);
  };

  return (
    <Button
      aria-label="Dark mode"
      aria-pressed={darkMode}
      className={className}
      onClick={toggleTheme}
      size="icon-lg"
      title={darkMode ? 'Switch to light mode' : 'Switch to dark mode'}
      variant="ghost"
    >
      <Icon aria-hidden="true" className={iconClassName} />
    </Button>
  );
};
