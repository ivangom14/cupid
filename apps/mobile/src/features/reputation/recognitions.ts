import AsyncStorage from '@react-native-async-storage/async-storage';
import { useCallback, useEffect, useState } from 'react';

import { scopedKey } from '@/data/storageScope';
import {
  NO_NOVELTIES,
  noveltiesSince,
  snapshotOf,
  type MyReputation,
  type Novelties,
  type SeenSnapshot,
} from '@/domain/reputation';
import { useAuth } from '@/session/authContext';

export const SEEN_KEY = 'logros.seen.v1';

async function read(key: string): Promise<SeenSnapshot | null> {
  try {
    const raw = await AsyncStorage.getItem(key);
    return raw ? (JSON.parse(raw) as SeenSnapshot) : null;
  } catch {
    return null;
  }
}

async function write(key: string, r: MyReputation): Promise<void> {
  try {
    await AsyncStorage.setItem(key, JSON.stringify(snapshotOf(r)));
  } catch {
    // best-effort: como mucho se repetiría una celebración
  }
}

/**
 * Novedades de «Logros» desde la última visita (R3), guardadas en el dispositivo por cuenta
 * (`cupii.scope.<cuenta>.logros.seen.v1`; solo nivel, ids de insignias y requisitos cumplidos).
 * Los requisitos recién cumplidos se marcan como vistos al momento (su animación es de un solo uso);
 * la subida de nivel y las insignias esperan a que la persona cierre la celebración (`acknowledge`).
 */
export function useNovelties(rep: MyReputation | undefined, active: boolean) {
  const { scope } = useAuth();
  // Solo cuentas: la demo no tiene reputación.
  const key = scope?.kind === 'account' ? scopedKey(scope, SEEN_KEY) : null;
  const [novelties, setNovelties] = useState<Novelties>(NO_NOVELTIES);
  const stamp = rep ? JSON.stringify(snapshotOf(rep)) : null;

  useEffect(() => {
    if (!key || !rep || !active) return;
    let live = true;
    void read(key).then((prev) => {
      if (!live) return;
      const found = noveltiesSince(prev, rep);
      setNovelties(found);
      if (found.levelUp === null && found.badges.length === 0) void write(key, rep);
    });
    return () => {
      live = false;
    };
    // `stamp` resume `rep`: solo se recalcula cuando cambia lo que se compara.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, stamp, active]);

  const acknowledge = useCallback(() => {
    setNovelties(NO_NOVELTIES);
    if (key && rep) void write(key, rep);
  }, [key, rep]);

  return { novelties, acknowledge };
}
