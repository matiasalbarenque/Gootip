import { defineConfig } from '@maizzle/framework';

export default defineConfig({
  content: ['emails/auth/**/*.vue'],
  output: {
    path: 'dist',
    extension: 'html',
  },
  plaintext: true,
});
