const { defineConfig, globalIgnores } = require('eslint/config');
const expo = require('eslint-config-expo/flat');
const prettier = require('eslint-config-prettier/flat');

module.exports = defineConfig([
  globalIgnores(['dist/*', 'coverage/*', '.expo/*', 'node_modules/*']),
  expo,
  prettier,
  {
    // Fase 14: `data/mock` es solo material de pruebas automatizadas; ningún código de la app lo
    // importa (también lo comprueba `src/test/noDemoInRuntime.test.ts`).
    files: ['src/**/*', 'app.config.ts'],
    ignores: [
      '**/*.test.ts',
      '**/*.test.tsx',
      '**/testSupport.ts',
      '**/testSupport.tsx',
      'src/test/**',
      'src/data/mock/**',
    ],
    rules: {
      'no-restricted-imports': [
        'error',
        {
          patterns: [
            {
              group: ['@/data/mock', '@/data/mock/*', '**/data/mock', '**/data/mock/*'],
              message:
                'The app never imports fixtures or mocks (phase 14): data/mock is test-only.',
            },
          ],
        },
      ],
    },
  },
]);
