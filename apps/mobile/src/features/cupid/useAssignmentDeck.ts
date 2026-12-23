import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore } from 'react';
import { AppState } from 'react-native';

import { prefetchPhoto } from '@/components/ProfilePhoto';
import { useRepositories } from '@/data/DataSourceProvider';
import {
  AssignmentError,
  type AssignedPair,
  type AssignmentBatch,
  type EvaluationDecision,
} from '@/domain/assignments';
import { ScopeDisposedError } from '@/domain/profile';

import { getEvaluationQueue, type EvaluationFailure, type EvaluationOp } from './evaluationQueue';

export const ASSIGNMENTS_KEY = ['cupid', 'assignments'] as const;
/** Parejas que se mantienen abiertas: la que se ve y la siguiente (precargada). */
export const WANT_OPEN = 2;

export type AssignmentDeckStatus =
  'loading' | 'ready' | 'empty' | 'error' | 'no_role' | 'daily_limit' | 'restricted';

/** Las URL firmadas de las fotos caducan antes que la asignación: se renuevan poco antes. */
export const MEDIA_REFRESH_MARGIN_MS = 60_000;
/** Cota inferior entre renovaciones (evita bucles si el reloj del dispositivo va desfasado). */
export const MEDIA_REFRESH_MIN_MS = 10_000;

export const UNAVAILABLE_NOTICE = 'Esta pareja ya no está disponible';
/**
 * Sin parejas: cada cuánto se vuelve a preguntar al servidor (solo con la pestaña visible y la app
 * en primer plano). El servidor genera parejas cada minuto; preguntar más a menudo no aporta.
 */
export const EMPTY_RECHECK_MS = 60_000;

/** Difiere una acción al final del efecto (evita setState síncrono dentro de un efecto). */
const later = (fn: () => void) => void Promise.resolve().then(fn);
const isDisposed = (e: unknown) => e instanceof ScopeDisposedError;
const code = (e: unknown) => (e instanceof AssignmentError ? e.code : null);

export const SAVED_FIT_NOTICE = '¡Flechazo enviado!';
export const SAVED_NO_FIT_NOTICE = 'Evaluación guardada';
export const ALREADY_RECORDED_NOTICE = 'Esta pareja ya estaba evaluada';
/** Cuánto dura el aviso de «registrada» (no bloquea nada). */
export const FEEDBACK_MS = 2500;

const NO_OPS: readonly EvaluationOp[] = [];
const noopSubscribe = () => () => undefined;
/** Operaciones tras las que la tarjeta ya no se muestra (en curso, confirmada o ya sin sentido). */
const hides = (op: EvaluationOp) =>
  op.status === 'pending' ||
  op.status === 'sending' ||
  op.status === 'confirmed' ||
  (op.status === 'rejected' && (op.reason === 'already_recorded' || op.reason === 'unavailable'));

export interface DeckFailure {
  assignmentId: string;
  reason: EvaluationFailure;
  retryAfterSeconds: number | null;
}

/**
 * Baraja de asignaciones de Cupido (cuentas, Fase 6). Muestra la pareja actual, confirma su
 * visualización (una vez por asignación, solo con la pestaña activa) y registra la decisión
 * `fit`/`no_fit` (definitiva, sin deshacer) con avance optimista a la siguiente pareja precargada.
 * El envío vive en una cola en memoria por cuenta (`evaluationQueue`). Los contadores solo cambian
 * con la confirmación del servidor. Nunca usa datos de la demo.
 */
export function useAssignmentDeck(active: boolean) {
  const { cupidAssignments: repo } = useRepositories();
  const client = useQueryClient();
  const [notice, setNotice] = useState<string | null>(null);
  const [refillError, setRefillError] = useState<unknown>(null);
  const [feedback, setFeedback] = useState<string | null>(null);
  const feedbackTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const handled = useRef(new Set<string>());
  const viewed = useRef(new Set<string>());
  const prefetched = useRef(new Set<string>());
  const refilling = useRef(false);
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      if (feedbackTimer.current) clearTimeout(feedbackTimer.current);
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
  const maxOpen = batch?.maxOpen ?? WANT_OPEN;

  // Cola de envío de esta cuenta (en memoria; se desecha con el repositorio).
  const queue = useMemo(
    () => (repo ? getEvaluationQueue(repo, client, maxOpen) : null),
    [repo, client, maxOpen],
  );
  const ops = useSyncExternalStore(
    queue ? queue.subscribe : noopSubscribe,
    queue ? queue.getSnapshot : () => NO_OPS,
    () => NO_OPS,
  );
  const hidden = new Set(ops.filter(hides).map((o) => o.assignmentId));
  const inFlight = ops.filter((o) => o.status === 'pending' || o.status === 'sending').length;
  const failedOp = ops.find((o) => o.status === 'failed');
  const limitHit = ops.some((o) => o.status === 'rejected' && o.reason === 'daily_limit');
  const noRoleOp = ops.some((o) => o.status === 'rejected' && o.reason === 'no_role');
  const restrictedOp = ops.some((o) => o.status === 'rejected' && o.reason === 'restricted');

  const items = (batch?.items.slice(0, batch.maxOpen) ?? []).filter(
    (i) => !hidden.has(i.assignmentId),
  );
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
      // Las pendientes de confirmar siguen abiertas en el servidor: se piden además de la reserva.
      const pending =
        queue?.getSnapshot().filter((o) => o.status === 'pending' || o.status === 'sending')
          .length ?? 0;
      const reply = await repo.requestAssignments(Math.min(maxOpen, WANT_OPEN + pending));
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
  }, [client, maxOpen, queue, repo]);

  /** «Buscar parejas» / deslizar hacia abajo: vuelve a preguntar ya (con indicador). */
  const [checking, setChecking] = useState(false);
  const recheck = useCallback(async () => {
    setChecking(true);
    try {
      await refill();
    } finally {
      if (mounted.current) setChecking(false);
    }
  }, [refill]);

  // La app en primer plano (en web, la pestaña del navegador visible).
  const [appActive, setAppActive] = useState(() => AppState.currentState !== 'background');
  useEffect(() => {
    const subscription = AppState.addEventListener('change', (state) => {
      setAppActive(state === 'active');
    });
    return () => subscription.remove();
  }, []);

  // Siempre una pareja de reserva: si quedan menos de WANT_OPEN y el servidor no está agotado.
  const loaded = batch !== undefined;
  const openCount = items.length;
  const exhausted = batch?.exhausted ?? false;
  useEffect(() => {
    if (loaded && openCount < Math.min(WANT_OPEN, maxOpen) && !exhausted && !refillError) {
      later(() => void refill());
    }
  }, [loaded, openCount, exhausted, maxOpen, refillError, refill]);

  // 429 al pedir parejas (límite por minuto del servidor): se espera lo que indica y se vuelve a
  // pedir una vez; mientras tanto se muestra «cargando», no un error. No es un bucle: cada nuevo 429
  // trae su propia espera y el límite se libera en menos de un minuto.
  const throttled = code(refillError) === 'rate_limited';
  const throttleWait =
    refillError instanceof AssignmentError ? (refillError.retryAfterSeconds ?? 0) : 0;
  useEffect(() => {
    if (!throttled || !active) return;
    const timer = setTimeout(
      () => {
        setRefillError(null);
        void refill();
      },
      Math.min(Math.max(throttleWait, 1), 60) * 1000,
    );
    return () => clearTimeout(timer);
  }, [throttled, throttleWait, active, refill]);

  // Sin parejas: se vuelve a preguntar al volver a la pestaña o a la app (o al montar con el
  // «agotado» ya en caché), y después cada EMPTY_RECHECK_MS mientras siga visible. Nunca en segundo
  // plano. Justo tras la respuesta «agotado» no se repite al instante.
  const outOfPairs = loaded && exhausted && openCount === 0 && repo !== undefined;
  const visible = active && appActive;
  const wasVisible = useRef(false);
  useEffect(() => {
    const resumed = visible && !wasVisible.current;
    wasVisible.current = visible;
    if (outOfPairs && resumed) later(() => void refill());
  }, [visible, outOfPairs, refill]);
  useEffect(() => {
    if (!outOfPairs || !visible) return;
    const timer = setInterval(() => void refill(), EMPTY_RECHECK_MS);
    return () => clearInterval(timer);
  }, [outOfPairs, visible, refill]);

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

  const showFeedback = useCallback((text: string) => {
    setFeedback(text);
    if (feedbackTimer.current) clearTimeout(feedbackTimer.current);
    feedbackTimer.current = setTimeout(() => setFeedback(null), FEEDBACK_MS);
  }, []);

  /**
   * Tras retirar una tarjeta resuelta, ¿falta reserva? La petición hecha al ocultarla ya pidió la
   * plaza de la pendiente (`WANT_OPEN + pendientes`): repetirla en cada confirmación duplicaba las
   * peticiones por voto y, votando deprisa, agotaba el límite del servidor (429).
   */
  const reserveShort = useCallback(() => {
    const b = client.getQueryData<AssignmentBatch>(ASSIGNMENTS_KEY);
    if (!b) return true;
    const gone = new Set(
      queue
        ?.getSnapshot()
        .filter(hides)
        .map((o) => o.assignmentId) ?? [],
    );
    const visible = b.items.slice(0, b.maxOpen).filter((i) => !gone.has(i.assignmentId)).length;
    return visible < Math.min(WANT_OPEN, b.maxOpen);
  }, [client, queue]);

  // Resultado de cada envío: confirmada ⇒ aviso y reposición; rechazada ⇒ se retira sin ruido.
  useEffect(() => {
    for (const op of ops) {
      if (op.status !== 'confirmed' && op.status !== 'rejected') continue;
      const mark = `${op.operationId}:${op.status}:${op.reason ?? ''}`;
      if (handled.current.has(mark)) continue;
      handled.current.add(mark);
      if (op.status === 'confirmed') {
        const text = op.decision === 'fit' ? SAVED_FIT_NOTICE : SAVED_NO_FIT_NOTICE;
        later(() => showFeedback(text));
        drop(op.assignmentId);
        later(() => {
          if (reserveShort()) void refill();
        });
      } else if (op.reason === 'already_recorded') {
        later(() => showFeedback(ALREADY_RECORDED_NOTICE));
        drop(op.assignmentId);
        later(() => {
          if (reserveShort()) void refill();
        });
      } else if (op.reason === 'unavailable') {
        later(() => setNotice(UNAVAILABLE_NOTICE));
        drop(op.assignmentId);
        later(() => {
          if (reserveShort()) void refill();
        });
      }
    }
  }, [drop, ops, refill, reserveShort, showFeedback]);

  /**
   * Registra la decisión sobre la pareja actual y avanza al instante (optimista). Una sola
   * operación por tarjeta: gesto, botón o teclado repetidos no duplican nada.
   */
  const evaluate = useCallback(
    (decision: EvaluationDecision): 'accepted' | 'ignored' => {
      if (!queue || !current) return 'ignored';
      setNotice(null);
      return queue.submit(current.assignmentId, decision) === 'accepted' ? 'accepted' : 'ignored';
    },
    [current, queue],
  );
  const retryFailed = useCallback(() => {
    if (failedOp) queue?.retry(failedOp.assignmentId);
  }, [failedOp, queue]);

  const dismissNotice = useCallback(() => setNotice(null), []);
  const retry = useCallback(() => {
    setRefillError(null);
    void query.refetch();
  }, [query]);

  const failure: unknown = query.isError ? query.error : refillError;
  let status: AssignmentDeckStatus;
  if (!repo) status = 'empty';
  else if (code(failure) === 'capability_restricted' || restrictedOp) status = 'restricted';
  else if (code(failure) === 'cupid_role_required' || noRoleOp) status = 'no_role';
  else if (limitHit) status = 'daily_limit';
  else if (current) status = 'ready';
  else if (throttled && !query.isError) status = 'loading';
  else if (failure && !isDisposed(failure)) status = 'error';
  else if (query.isPending || !exhausted) status = 'loading';
  else status = 'empty';

  return {
    status,
    current,
    next,
    notice,
    dismissNotice,
    evaluate,
    /** Hay envíos sin confirmar: indicador discreto «Guardando…». */
    saving: inFlight > 0,
    /** Aviso breve de «registrada» (solo tras la confirmación del servidor). */
    feedback,
    /** Un envío falló del todo: «No se ha podido guardar tu evaluación» + «Reintentar». */
    failed: failedOp
      ? ({
          assignmentId: failedOp.assignmentId,
          reason: failedOp.reason ?? 'unknown',
          retryAfterSeconds: failedOp.retryAfterSeconds,
        } satisfies DeckFailure)
      : null,
    retryFailed,
    retry,
    /** Sin parejas: buscar de nuevo ahora (botón o deslizar hacia abajo). */
    recheck,
    /** Hay una búsqueda manual en curso (indicador del deslizar hacia abajo). */
    checking,
    errorMessage:
      code(failure) === 'rate_limited'
        ? 'Demasiadas peticiones seguidas. Espera unos segundos y reintenta.'
        : undefined,
  };
}
