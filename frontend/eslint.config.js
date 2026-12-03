import js from '@eslint/js';
import prettier from 'eslint-config-prettier';
import svelte from 'eslint-plugin-svelte';
import globals from 'globals';
import ts from 'typescript-eslint';

/**
 * Правила ESLint для кабинета OCR.
 * typescript-eslint + eslint-plugin-svelte; prettier отключает форматные
 * правила (формат держит Prettier).
 */
export default ts.config(
  js.configs.recommended,
  ...ts.configs.recommended,
  ...svelte.configs['flat/recommended'],
  prettier,
  ...svelte.configs['flat/prettier'],
  {
    languageOptions: {
      globals: { ...globals.browser, ...globals.node },
    },
  },
  {
    files: ['**/*.svelte', '**/*.svelte.ts'],
    languageOptions: {
      parserOptions: { parser: ts.parser },
    },
  },
  {
    files: ['src/**/*.{ts,svelte}'],
    ignores: ['src/lib/api/**'],
    rules: {
      'no-restricted-globals': [
        'error',
        { name: 'fetch', message: 'HTTP-запросы проходят через src/lib/api.' },
      ],
      'no-restricted-imports': [
        'error',
        {
          patterns: [
            {
              group: ['**/api/schema', '**/api/schema.*'],
              message: 'Типы сервера экспортирует фасад src/lib/api.',
            },
          ],
        },
      ],
    },
  },
  {
    files: ['src/routes/**/*.{ts,svelte}'],
    rules: {
      'no-restricted-imports': [
        'error',
        {
          patterns: [
            {
              group: ['**/api', '**/api/*'],
              message: 'Маршрут собирает экран. Данные предоставляет модуль кабинета.',
            },
          ],
        },
      ],
    },
  },
  {
    ignores: [
      'build/',
      'test-results/',
      'playwright-report/',
      '.svelte-kit/',
      'node_modules/',
      'src/lib/api/schema.d.ts',
    ],
  },
);
