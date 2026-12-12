// Repositorio de asignaciones de Cupido contra la API (Fase 5, cuentas). El servidor decide qué
// parejas ve cada Cupido; aquí solo se piden, se confirman y se mapean a dominio. Nunca recurre al
// mock. Tras `dispose` ninguna petición sale ni resuelve (cierre de sesión / cambio de cuenta).
import type {
  AssignmentRequest,
  CupidAssignment,
  CupidAssignmentBatch,
} from '@/contracts/api.generated';
import { ScopeDisposedError } from '@/domain/profile';
import type { AssignedPair, AssignmentBatch } from '@/domain/assignments';

import type { CupidAssignmentsRepository } from '../repositories';
import { translateAssignmentError } from './errors';
import { toAssignedPair } from './mappers';
import type { ApiTransport } from './transport';

const BASE = '/cupid/assignments';

export interface ApiCupidRepository extends CupidAssignmentsRepository {
  dispose(): void;
}

export function createApiCupidRepository(transport: ApiTransport): ApiCupidRepository {
  const controller = new AbortController();
  const live = () => {
    if (controller.signal.aborted) throw new ScopeDisposedError();
  };
  const url = (path: string) => transport.absoluteUrl(path);

  const guard = async <T>(work: () => Promise<T>): Promise<T> => {
    live();
    let result: T;
    try {
      result = await work();
    } catch (error) {
      if (controller.signal.aborted) throw new ScopeDisposedError();
      throw translateAssignmentError(error);
    }
    if (controller.signal.aborted) throw new ScopeDisposedError();
    return result;
  };

  const toBatch = (b: CupidAssignmentBatch): AssignmentBatch => ({
    items: b.items.map((a) => toAssignedPair(a, url)),
    maxOpen: b.maxOpen,
    exhausted: b.exhausted,
    previewNavigation: b.previewNavigation,
  });
  // Los ids viajan en la ruta: se codifican por si el servidor cambia su formato.
  const one = (id: string) => `${BASE}/${encodeURIComponent(id)}`;

  return {
    listAssignments: () =>
      guard(async () =>
        toBatch(await transport.request<CupidAssignmentBatch>({ method: 'GET', path: BASE })),
      ),
    requestAssignments: (want) =>
      guard(async () => {
        const body: AssignmentRequest = { want };
        return toBatch(
          await transport.request<CupidAssignmentBatch>({ method: 'POST', path: BASE, body }),
        );
      }),
    getAssignment: (id) =>
      guard(async (): Promise<AssignedPair> =>
        toAssignedPair(
          await transport.request<CupidAssignment>({ method: 'GET', path: one(id) }),
          url,
        ),
      ),
    confirmView: (id) =>
      guard(async (): Promise<AssignedPair> =>
        toAssignedPair(
          await transport.request<CupidAssignment>({ method: 'POST', path: `${one(id)}/view` }),
          url,
        ),
      ),
    previewSkip: (id) =>
      guard(async () => {
        await transport.request<void>({ method: 'POST', path: `${one(id)}/preview-skip` });
      }),
    dispose: () => controller.abort(),
  };
}
