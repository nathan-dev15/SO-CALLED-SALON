import {fileURLToPath} from 'node:url';
import {mergeConfig} from 'vitest/config';
import base from './vitest.config.mts';
const at = (p: string) => fileURLToPath(new URL(p, import.meta.url));
import {readFileSync} from 'node:fs';
const exports = JSON.parse(readFileSync(at('./packages/ui/package.json'), 'utf8')).exports as Record<string, string>;
const ui = Object.entries(exports).filter(([k]) => !k.includes('*')).map(([k, v]) => ({find: new RegExp(`^@salon/ui${k.slice(1).replaceAll('.', '\\.')}$`), replacement: at(`./packages/ui/${v.slice(2)}`)}));
export default mergeConfig(base, {resolve: {alias: [...ui, {find: /^next\/(navigation|link)$/, replacement: at('./apps/web/node_modules/next/') + '$1.js'}]}});
