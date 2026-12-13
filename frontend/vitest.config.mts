import {fileURLToPath} from 'node:url';
import {defineConfig} from 'vitest/config';

// Tests sit next to the code. `*.test.ts` runs in Node (server code), `*.test.tsx` in jsdom (components).
const include = (extension: string) => [`{apps,packages}/**/*.test.${extension}`];
const exclude = ['**/node_modules/**', '**/.next/**'];

export default defineConfig({
  resolve: {
    // Next.js resolves `server-only` to a no-op on the server; its default export throws elsewhere.
    alias: {'server-only': fileURLToPath(new URL('./test/server-only.ts', import.meta.url))},
    dedupe: ['react', 'react-dom'],
  },
  oxc: {jsx: {runtime: 'automatic'}},
  test: {
    clearMocks: true,
    unstubEnvs: true,
    unstubGlobals: true,
    projects: [
      {extends: true, test: {name: 'node', environment: 'node', include: include('ts'), exclude}},
      {extends: true, test: {name: 'dom', environment: 'jsdom', include: include('tsx'), exclude, setupFiles: ['./test/setup-dom.ts']}},
    ],
  },
});
