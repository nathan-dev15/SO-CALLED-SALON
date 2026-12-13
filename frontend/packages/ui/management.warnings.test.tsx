import {render, screen} from '@testing-library/react';
import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import {resolve} from 'node:path';
import {afterEach, expect, it, vi} from 'vitest';

// The apps compile this package with Next's SWC, whose output differs from Vitest's compiler when a `key`
// follows a spread. Only the SWC build raises React's key warning, so render that build here.
async function compileAsNext(file: string): Promise<typeof import('./management')> {
  const swc = createRequire(resolve('apps/web/package.json'))('next/dist/build/swc');
  await swc.loadBindings();
  const {code} = await swc.transform(readFileSync(file, 'utf8'), {
    filename: file,
    jsc: {parser: {syntax: 'typescript', tsx: true}, transform: {react: {runtime: 'automatic', development: true}}, target: 'es2022'},
    module: {type: 'commonjs'},
  });
  const compiled = {exports: {}};
  new Function('require', 'module', 'exports', code)(createRequire(file), compiled, compiled.exports);
  return compiled.exports as typeof import('./management');
}

afterEach(() => vi.restoreAllMocks());

it('renders option fields without React warnings', async () => {
  const {RecordEditor} = await compileAsNext(resolve('packages/ui/management.tsx'));
  const error = vi.spyOn(console, 'error').mockImplementation(() => {});
  const fields = [{name: 'role', type: 'text', options: ['STYLIST']}];

  render(<RecordEditor fields={fields} action={async () => ''} />);
  render(<RecordEditor fields={fields} row={{id: '1', values: {role: 'STYLIST'}}} action={async () => ''} />);

  expect(screen.getAllByRole('combobox')).toHaveLength(2);
  expect(error).not.toHaveBeenCalled();
});
