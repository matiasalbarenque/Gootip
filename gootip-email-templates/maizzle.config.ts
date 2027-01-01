import { defineConfig } from '@maizzle/framework';

export default defineConfig({
  content: ['src/emails/auth/**/*.vue'],
  components: {
    source: [{ path: 'src/components/layout', prefix: '', pathPrefix: false }],
  },
  output: {
    path: 'dist',
    extension: 'html',
  },
  plaintext: true,
});
