import {
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
  type QueryClient,
} from '@tanstack/react-query';
import { useEffect } from 'react';

import type { AppealOut, BlockOut, SafetyStatus } from '@/contracts/api.generated';
import { useRepositories } from '@/data/DataSourceProvider';
import { useAuth } from '@/session/authContext';
import type { AssignmentBatch } from '@/domain/assignments';
import type { ConnectionPage, RecommendationList } from '@/domain/connections';
import type { ReportCategory, SafetyTarget } from '@/domain/safety';
import { ASSIGNMENTS_KEY } from '@/features/cupid/useAssignmentDeck';
import { dropConversation } from '@/features/chat/cache';
import { CONNECTIONS_KEY, connectionKey, FEED_KEY, IMPACT_KEY } from '@/features/connections/hooks';

/** Las claves no llevan la cuenta: la caché global se vacía al cambiar de ámbito (`ScopedProviders`). */
export const SAFETY_STATUS_KEY = ['safety', 'status'] as const;
export const SAFETY_CENTER_KEY = ['safety', 'center'] as const;
export const BLOCKS_KEY = ['safety', 'blocks'] as const;
export const CATEGORIES_KEY = ['safety', 'categories'] as const;
export const REPORTS_KEY = ['safety', 'reports'] as const;
export const MEASURES_KEY = ['safety', 'measures'] as const;
const DEMO_RECOMMENDATIONS_KEY = ['recommendations'] as const;

export function useSafetyRepository() {
  return useRepositories().safety;
}

/** Estado propio (suspendida / capacidades restringidas). Solo cuentas: la demo nunca se suspende. */
export function useSafetyStatus() {
  const repo = useSafetyRepository();
  return useQuery({
    queryKey: SAFETY_STATUS_KEY,
    queryFn: () => repo.getStatus(),
    enabled: repo.source === 'api',
    staleTime: 60_000,
  });
}

/**
 * Escucha las señales del transporte (403 `account_suspended` / `capability_restricted` de
 * CUALQUIER ruta) y recupera el estado real del servidor. Se monta una vez, en los proveedores.
 */
export function useSafetySignals() {
  const { transport } = useAuth();
  const qc = useQueryClient();
  useEffect(() => {
    return transport?.subscribeSafety?.((signal) => {
      if (signal === 'suspended') {
        qc.setQueryData<SafetyStatus>(SAFETY_STATUS_KEY, (old) => ({
          policyVersion: old?.policyVersion ?? '',
          restricted: old?.restricted ?? [],
          suspended: true,
        }));
      }
      void qc.invalidateQueries({ queryKey: SAFETY_STATUS_KEY });
    });
  }, [transport, qc]);
}

export function useSafetyCenter() {
  const repo = useSafetyRepository();
  return useQuery({
    queryKey: SAFETY_CENTER_KEY,
    queryFn: () => repo.getCenter(),
    staleTime: 5 * 60_000,
  });
}

export function useReportCategories(enabled = true) {
  const repo = useSafetyRepository();
  return useQuery({
    queryKey: CATEGORIES_KEY,
    queryFn: () => repo.getCategories(),
    enabled,
    staleTime: 10 * 60_000,
  });
}

export function useBlockedPeople() {
  const repo = useSafetyRepository();
  return useInfiniteQuery({
    queryKey: BLOCKS_KEY,
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) => repo.listBlocks(pageParam),
    getNextPageParam: (last) => last.nextCursor ?? undefined,
    staleTime: 0,
  });
}

export function useMyReports() {
  const repo = useSafetyRepository();
  return useInfiniteQuery({
    queryKey: REPORTS_KEY,
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) => repo.listReports(pageParam),
    getNextPageParam: (last) => last.nextCursor ?? undefined,
    staleTime: 0,
  });
}

export function useMeasures() {
  const repo = useSafetyRepository();
  return useQuery({
    queryKey: MEASURES_KEY,
    queryFn: () => repo.getMeasures(),
    staleTime: 0,
  });
}

/** Bloquea (idempotente por `operationId`). No toca las pantallas: eso lo hace `applySafetyEffects`. */
export function useBlock() {
  const repo = useSafetyRepository();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      target,
      operationId,
    }: {
      target: SafetyTarget;
      operationId: string;
    }): Promise<BlockOut> => repo.block(target.ref, operationId, target.name),
    onSuccess: () => void qc.invalidateQueries({ queryKey: BLOCKS_KEY }),
  });
}

export function useReport() {
  const repo = useSafetyRepository();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      target,
      category,
      description,
      operationId,
    }: {
      target: SafetyTarget;
      category: ReportCategory;
      description: string | null;
      operationId: string;
    }) => repo.report({ target: target.ref, category, description, operationId }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: REPORTS_KEY }),
  });
}

/** Desbloquear solo quita el bloqueo: nunca restaura conexiones, propuestas ni parejas. */
export function useUnblock() {
  const repo = useSafetyRepository();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (blockId: string) => repo.unblock(blockId),
    onSuccess: () => void qc.invalidateQueries({ queryKey: BLOCKS_KEY }),
  });
}

export function useAppeal() {
  const repo = useSafetyRepository();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      measureId,
      statement,
      operationId,
    }: {
      measureId: string;
      statement: string | null;
      operationId: string;
    }): Promise<AppealOut> => repo.appeal(measureId, statement, operationId),
    onSuccess: () => void qc.invalidateQueries({ queryKey: MEASURES_KEY }),
  });
}

/**
 * Retira el contenido afectado de las pantallas y recarga lo que el servidor haya cambiado. Se llama
 * al CERRAR el flujo (no al confirmar la acción), para no desmontar la hoja de confirmación.
 * Bloquear toca todo (pareja, propuesta, conexión); denunciar solo saca de la pareja de Cupido (el
 * servidor la libera sin voto).
 */
export function applySafetyEffects(
  qc: QueryClient,
  target: SafetyTarget,
  action: 'block' | 'report',
): void {
  const { kind, id } = target.ref;
  if (kind === 'assignment_member') {
    qc.setQueryData<AssignmentBatch>(ASSIGNMENTS_KEY, (b) =>
      b ? { ...b, items: b.items.filter((i) => i.assignmentId !== id) } : b,
    );
    void qc.invalidateQueries({ queryKey: ASSIGNMENTS_KEY });
  }
  if (action !== 'block') return;
  if (kind === 'recommendation') {
    qc.setQueryData<RecommendationList>(FEED_KEY, (l) =>
      l ? { ...l, items: l.items.filter((r) => r.id !== id) } : l,
    );
    qc.setQueryData<{ id: string }[]>(DEMO_RECOMMENDATIONS_KEY, (l) =>
      l?.filter((r) => r.id !== id),
    );
  }
  if (kind === 'match' || kind === 'conversation') {
    // Bloquear termina el match, y con él la conversación (mismo id): nada de ella queda en pantalla.
    dropConversation(qc, id);
    qc.setQueryData<{ pages: ConnectionPage[]; pageParams: unknown[] }>(CONNECTIONS_KEY, (d) =>
      d
        ? {
            ...d,
            pages: d.pages.map((p) => ({ ...p, items: p.items.filter((c) => c.id !== id) })),
          }
        : d,
    );
    qc.removeQueries({ queryKey: connectionKey(id) });
  }
  void qc.invalidateQueries({ queryKey: FEED_KEY });
  void qc.invalidateQueries({ queryKey: CONNECTIONS_KEY });
  void qc.invalidateQueries({ queryKey: ASSIGNMENTS_KEY });
  void qc.invalidateQueries({ queryKey: IMPACT_KEY });
}
