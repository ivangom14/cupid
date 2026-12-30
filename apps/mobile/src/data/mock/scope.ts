import type { StorageScope } from '@/domain/auth/types';
import { scopedKey } from '@/data/storageScope';

/**
 * Ámbito local de las fixtures (Fase 14). `data/mock` es SOLO material de pruebas automatizadas:
 * la app nunca lo importa (regla de ESLint y `src/test/noDemoInRuntime.test.ts`).
 */
export const FIXTURE_SCOPE: StorageScope = { kind: 'account', accountId: 'fixture-account' };

/** Clave completa (`cupii.scope.fixture-account.<clave>`) en el ámbito de las fixtures. */
export const fixtureKey = (key: string): string => scopedKey(FIXTURE_SCOPE, key);
