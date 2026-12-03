/** Вынести стартовый скрипт SvelteKit для script-src 'self', сохраняя currentScript. */
import { createHash } from 'node:crypto';
import { readFile, writeFile } from 'node:fs/promises';

const file = new URL('../build/index.html', import.meta.url);
const html = await readFile(file, 'utf8');
const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)];
if (
  scripts.length !== 1 ||
  !scripts[0][1].includes('document.currentScript.parentElement')
) {
  throw new Error(
    'Изменился формат стартового скрипта SvelteKit. Проверьте собранный index.html.',
  );
}
const code = scripts[0][1];
const digest = createHash('sha256').update(code).digest('hex').slice(0, 16);
const path = '_app/immutable/entry/bootstrap.' + digest + '.js';
await writeFile(new URL(path, file), code);
await writeFile(
  file,
  html.replace(scripts[0][0], '<script src="/' + path + '"></script>'),
);
