import { defineConfig } from '@maizzle/framework';

export default defineConfig({
  content: ['emails/auth/**/*.vue'],
  components: {
    source: [{ path: 'components/layout', prefix: '', pathPrefix: false }],
  },
  output: {
    path: 'dist',
    extension: 'html',
  },
  plaintext: true,
});
