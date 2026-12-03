import { execFileSync } from 'node:child_process';
import { readFile, mkdtemp, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import openapiTS, { astToString } from 'openapi-typescript';

const schema = new URL('../../src/lib/api/schema.d.ts', import.meta.url);
const dir = await mkdtemp(join(tmpdir(), 'ocr-openapi-'));
try {
  const file = join(dir, 'openapi.json');
  execFileSync(
    'uv',
    ['run', '--locked', 'python', '-m', 'scripts.export_openapi', file],
    {
      cwd: new URL('../../../', import.meta.url),
      stdio: 'inherit',
    },
  );
  const generated = astToString(
    await openapiTS(JSON.parse(await readFile(file, 'utf8'))),
  ).replaceAll('\r\n', '\n');
  if (process.argv.includes('--check')) {
    if ((await readFile(schema, 'utf8')).replaceAll('\r\n', '\n') !== generated) {
      throw new Error('Схема API изменилась. Выполните pnpm gen:api.');
    }
  } else await writeFile(schema, generated);
} finally {
  await rm(dir, { recursive: true, force: true });
}
