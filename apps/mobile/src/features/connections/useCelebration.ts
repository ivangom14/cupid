import { useQueryClient } from '@tanstack/react-query';
import { useCallback, useEffect, useRef, useState } from 'react';

import { useConnectionsRepository } from './hooks';

interface Options {
  /** La pantalla está visible (primer plano y pestaña activa). */
  active: boolean;
  /** Matches aún sin celebrar según el feed (orienta; la lista de conexiones manda). */
  pending: number;
}

/**
 * Cola de celebraciones de match. Una conexión se celebra UNA vez: el servidor lo registra con
 * `POST /matches/{id}/celebrated` (en `MatchMoment`) y aquí se recuerdan en memoria las ya
 * mostradas en esta sesión. Una celebración solo nace de un `matchId` real: del recibo de la
 * aceptación o de `celebrate: true` en la lista del servidor (al abrir la app o volver a «Para ti»).
 */
export function useCelebration({ active, pending }: Options) {
  const repo = useConnectionsRepository();
  const qc = useQueryClient();
  const [matchId, setMatchId] = useState<string | null>(null);
  const seen = useRef(new Set<string>());
  const looking = useRef(false);

  const show = useCallback((id: string) => {
    if (seen.current.has(id)) return;
    seen.current.add(id);
    setMatchId(id);
  }, []);
  const dismiss = useCallback(() => setMatchId(null), []);

  useEffect(() => {
    if (!repo || !active || pending <= 0 || matchId !== null || looking.current) return;
    looking.current = true;
    let cancelled = false;
    repo
      .listConnections(null)
      .then((page) => {
        if (cancelled) return;
        const next = page.items.find((c) => c.celebrate && !seen.current.has(c.id));
        if (next) show(next.id);
      })
      .catch(() => undefined)
      .finally(() => {
        looking.current = false;
      });
    return () => {
      cancelled = true;
      looking.current = false;
    };
  }, [repo, active, pending, matchId, show]);

  /** Tras celebrar: el servidor ya no la marca; se recargan lista y feed. */
  const celebrated = useCallback(() => {
    void qc.invalidateQueries({ queryKey: ['connections'] });
  }, [qc]);

  return { matchId, show, dismiss, celebrated };
}
