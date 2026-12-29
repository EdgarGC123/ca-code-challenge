import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';

// DEC-054 / DEC-061: two entries, stable file names (no hashes), output in dist/.
// main.css is linked from the base template on every page; brand-list.js only on /.
export default defineConfig({
  plugins: [react()],
  build: {
    outDir: 'dist',
    rollupOptions: {
      input: {
        main: 'scss/main.scss',
        'brand-list': 'src/brand-list/main.tsx',
      },
      output: {
        entryFileNames: '[name].js',
        chunkFileNames: '[name].js',
        assetFileNames: '[name][extname]',
      },
    },
  },
  test: {
    environment: 'jsdom',
  },
});
