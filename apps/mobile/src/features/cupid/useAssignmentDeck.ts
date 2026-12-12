import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useCallback, useEffect, useRef, useState } from 'react';

import { prefetchPhoto } from '@/components/ProfilePhoto';
import { useRepositories } from '@/data/DataSourceProvider';
import { AssignmentError, type AssignedPair, type AssignmentBatch } from '@/domain/assignments';
import { ScopeDisposedError } from '@/domain/profile';

export const ASSIGNMENTS_KEY = ['cupid', 'assignments'] as const;
/** Parejas que se mantienen abiertas: la que se ve y la siguiente (precargada). */
export const WANT_OPEN = 2;

export type AssignmentDeckStatus = 'loading' | 'ready' | 'empty' | 'error' | 'no_role';

/** Las URL firmadas de las fotos caducan antes que la asignación: se renuevan poco antes. */
export const MEDIA_REFRESH_MARGIN_MS = 60_000;
/** Cota inferior entre renovaciones (evita bucles si el reloj del dispositivo va desfasado). */
export const MEDIA_REFRESH_MIN_MS = 10_000;

export const UNAVAILABLE_NOTICE = 'Esta pareja ya no está disponible';

/** Difiere una acción al final del efecto (evita setState síncrono dentro de un efecto). */
const later = (fn: () => void) => void Promise.resolve().then(fn);
const isDisposed = (e: unknown) => e instanceof ScopeDisposedError;
const code = (e: unknown) => (e instanceof AssignmentError ? e.code : null);

/**
 * Baraja de asignaciones de Cupido (cuentas). NO registra votos: solo muestra la pareja actual,
 * confirma su visualización (una vez por asignación, solo con la pestaña activa) y, si el servidor
 * lo permite, navega con `preview-skip` (prueba, no cuenta). Nunca usa datos de la demo.
 */
export function useAssignmentDeck(active: boolean) {
  const { cupidAssignments: repo } = useRepositories();
  const client = useQueryClient();
  const [notice, setNotice] = useState<string | null>(null);
  const [refillError, setRefillError] = useState<unknown>(null);
  const [skipping, setSkipping] = useState(false);
  const viewed = useRef(new Set<string>());
  const prefetched = useRef(new Set<string>());
  const refilling = useRef(false);
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  const query = useQuery({
    queryKey: ASSIGNMENTS_KEY,
    queryFn: () =>
      repo ? repo.listAssignments() : Promise.reject(new Error('No assignments source.')),
    enabled: repo !== undefined,
    staleTime: Infinity,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  });
  const batch = query.data;
  const items = batch?.items.slice(0, batch.maxOpen) ?? [];
  const current: AssignedPair | undefined = items[0];
  const next: AssignedPair | undefined = items[1];

  const patch = useCallback(
    (fn: (b: AssignmentBatch) => AssignmentBatch) =>
      client.setQueryData<AssignmentBatch>(ASSIGNMENTS_KEY, (b) => (b ? fn(b) : b)),
    [client],
  );
  const drop = useCallback(
    (id: string) => patch((b) => ({ ...b, items: b.items.filter((i) => i.assignmentId !== id) })),
    [patch],
  );

  /** Pide otra pareja (sin ruido): el servidor devuelve todas las abiertas, la más antigua primero. */
  const refill = useCallback(async () => {
    if (!repo || refilling.current) return;
    refilling.current = true;
    try {
      const reply = await repo.requestAssignments(WANT_OPEN);
      // Sin parejas y sin marca de agotado: se trata como agotado (evita pedir en bucle).
      const fresh = reply.items.length === 0 ? { ...reply, exhausted: true } : reply;
      if (mounted.current) {
        setRefillError(null);
        client.setQueryData(ASSIGNMENTS_KEY, fresh);
      }
    } catch (e) {
      if (!isDisposed(e) && mounted.current) setRefillError(e);
    } finally {
      refilling.current = false;
    }
  }, [client, repo]);

  // Siempre una pareja de reserva: si quedan menos de WANT_OPEN y el servidor no está agotado.
  const loaded = batch !== undefined;
  const openCount = items.length;
  const exhausted = batch?.exhausted ?? false;
  const maxOpen = batch?.maxOpen ?? WANT_OPEN;
  useEffect(() => {
    if (loaded && openCount < Math.min(WANT_OPEN, maxOpen) && !exhausted && !refillError) {
      later(() => void refill());
    }
  }, [loaded, openCount, exhausted, maxOpen, refillError, refill]);

  // Precarga: datos (ya en caché) + foto principal de cada persona de la actual y la siguiente.
  const currentId = current?.assignmentId;
  const nextId = next?.assignmentId;
  useEffect(() => {
    for (const pair of [current, next]) {
      if (!pair || prefetched.current.has(pair.assignmentId)) continue;
      prefetched.current.add(pair.assignmentId);
      prefetchPhoto(pair.first.photos[0]);
      prefetchPhoto(pair.second.photos[0]);
    }
    // Solo cuando cambian las asignaciones mostradas.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [currentId, nextId]);

  // URL de fotos de la actual y la siguiente: antes de que caduquen se vuelve a pedir la lista (GET,
  // sin efectos) para recibir URL nuevas; así nunca se muestran fotos con una firma vencida.
  const refreshAt = [current, next]
    .filter((p): p is AssignedPair => p !== undefined)
    .map((p) => ({ media: Date.parse(p.mediaExpiresAt), own: Date.parse(p.expiresAt) }))
    .filter((t) => t.media < t.own)
    .reduce<number | undefined>(
      (min, t) => (min === undefined ? t.media : Math.min(min, t.media)),
      undefined,
    );
  useEffect(() => {
    if (!repo || !active || refreshAt === undefined || Number.isNaN(refreshAt)) return;
    const delay = Math.max(MEDIA_REFRESH_MIN_MS, refreshAt - Date.now() - MEDIA_REFRESH_MARGIN_MS);
    const timer = setTimeout(() => {
      repo.listAssignments().then(
        (fresh) => {
          if (mounted.current) client.setQueryData(ASSIGNMENTS_KEY, fresh);
        },
        () => undefined,
      );
    }, delay);
    return () => clearTimeout(timer);
  }, [active, client, refreshAt, repo]);

  /** Una asignación que el servidor ya no sirve se retira y se pide otra. */
  const handleGone = useCallback(
    (id: string, error: unknown) => {
      const c = code(error);
      if (c === 'assignment_unavailable') setNotice(UNAVAILABLE_NOTICE);
      drop(id);
      void refill();
    },
    [drop, refill],
  );

  // Visualización real: la pareja actual se muestra con la pestaña en primer plano.
  useEffect(() => {
    if (!repo || !active || !current || viewed.current.has(current.assignmentId)) return;
    const id = current.assignmentId;
    if (current.viewed) {
      viewed.current.add(id);
      return;
    }
    if (Date.parse(current.expiresAt) <= Date.now()) {
      // Vencida mientras la pestaña estaba en segundo plano: se pide otra sin ruido.
      viewed.current.add(id);
      drop(id);
      later(() => void refill());
      return;
    }
    viewed.current.add(id);
    repo.confirmView(id).then(
      () => {
        if (mounted.current) {
          patch((b) => ({
            ...b,
            items: b.items.map((i) => (i.assignmentId === id ? { ...i, viewed: true } : i)),
          }));
        }
      },
      (e: unknown) => {
        if (isDisposed(e) || !mounted.current) return;
        const c = code(e);
        if (
          c === 'assignment_expired' ||
          c === 'assignment_unavailable' ||
          c === 'assignment_not_found'
        ) {
          handleGone(id, e);
        } else {
          // Fallo transitorio: se reintentará al volver a mostrarse (cambio de pestaña/pareja).
          viewed.current.delete(id);
        }
      },
    );
  }, [active, current, drop, handleGone, patch, refill, repo]);

  /** Solo prueba (no cuenta): cierra la actual sin votar y avanza a la siguiente. */
  const previewSkip = useCallback(async () => {
    if (!repo || !current || skipping || !batch?.previewNavigation) return;
    const id = current.assignmentId;
    setSkipping(true);
    setNotice(null);
    try {
      await repo.previewSkip(id);
      if (mounted.current) {
        drop(id);
        void refill();
      }
    } catch (e) {
      if (isDisposed(e) || !mounted.current) return;
      const c = code(e);
      if (
        c === 'assignment_expired' ||
        c === 'assignment_unavailable' ||
        c === 'assignment_not_found'
      ) {
        handleGone(id, e);
      } else if (c === 'rate_limited') {
        setNotice('Vas muy rápido. Espera unos segundos e inténtalo de nuevo.');
      } else {
        setNotice('No se pudo cambiar de pareja. Inténtalo de nuevo.');
      }
    } finally {
      if (mounted.current) setSkipping(false);
    }
  }, [batch?.previewNavigation, current, drop, handleGone, refill, repo, skipping]);

  const dismissNotice = useCallback(() => setNotice(null), []);
  const retry = useCallback(() => {
    setRefillError(null);
    void query.refetch();
  }, [query]);

  const failure: unknown = query.isError ? query.error : refillError;
  let status: AssignmentDeckStatus;
  if (!repo) status = 'empty';
  else if (code(failure) === 'cupid_role_required') status = 'no_role';
  else if (current) status = 'ready';
  else if (failure && !isDisposed(failure)) status = 'error';
  else if (query.isPending || !exhausted) status = 'loading';
  else status = 'empty';

  return {
    status,
    current,
    next,
    notice,
    dismissNotice,
    previewNavigation: batch?.previewNavigation ?? false,
    skipping,
    previewSkip,
    retry,
    errorMessage:
      code(failure) === 'rate_limited'
        ? 'Demasiadas peticiones seguidas. Espera unos segundos y reintenta.'
        : undefined,
  };
}
