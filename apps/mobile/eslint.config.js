const { defineConfig, globalIgnores } = require('eslint/config');
const expo = require('eslint-config-expo/flat');
const prettier = require('eslint-config-prettier/flat');

module.exports = defineConfig([
  globalIgnores(['dist/*', 'coverage/*', '.expo/*', 'node_modules/*']),
  expo,
  prettier,
  {
    files: ['src/features/**/*', 'src/app/**/*'],
    ignores: ['**/*.test.ts', '**/*.test.tsx'],
    rules: {
      'no-restricted-imports': [
        'error',
        {
          patterns: [
            {
              group: ['@/data/mock', '@/data/mock/*', '**/data/mock', '**/data/mock/*'],
              message: 'Screens must not import fixtures or mocks; use repositories via hooks.',
            },
          ],
        },
      ],
    },
  },
]);
