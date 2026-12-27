import { defineConfig } from 'vite';

export default defineConfig({
  esbuild: { jsx: 'automatic' },
  resolve: { tsconfigPaths: true },
  build: {
    rolldownOptions: {
      checks: { moduleLevelDirective: false },
    },
  },
});
