// Seguridad de la demo (Fase 8): TODO es local y efímero (memoria, por ámbito de la demo). Nunca
// llama a la API ni toca cuentas reales; bloqueos y denuncias solo existen en este dispositivo y la
// interfaz los marca como «Demo». Sin suspensión ni restricciones.
import type {
  AppealOut,
  BlockOut,
  CategoryOut,
  ReportCategory,
  SafetyCenter,
  TargetKind,
} from '@/contracts/api.generated';
import { SafetyError } from '@/domain/safety';

import type { SafetyRepository } from '../repositories';

const ALL: TargetKind[] = ['assignment_member', 'recommendation', 'match', 'profile', 'photo'];
const CATEGORIES: ReportCategory[] = [
  'fake_profile',
  'underage',
  'harassment',
  'threats',
  'hate',
  'inappropriate_photos',
  'sexual_content',
  'unauthorized_photos',
  'scam',
  'spam',
  'abusive_behaviour',
  'safety_risk',
  'other',
];

/** Contenido de ejemplo de la demo (el real viene del servidor). */
export const DEMO_CENTER: SafetyCenter = {
  version: 'demo',
  draft: true,
  draftNotice: 'Borrador de demostración: los textos definitivos requieren revisión jurídica.',
  emergencyNotice: 'Si tú o alguien está en peligro inmediato, llama al 112.',
  norms: [
    {
      id: 'respect',
      title: 'Respeto ante todo',
      body: 'Trata a las demás personas como te gustaría que te trataran.',
    },
  ],
  tips: [
    {
      id: 'first_meeting',
      title: 'Antes de quedar',
      body: 'Queda en un lugar público y avisa a alguien de confianza.',
    },
  ],
  helpLines: [
    {
      id: 'emergencies',
      title: 'Emergencias',
      body: 'Si tú o alguien está en peligro inmediato, llama al 112.',
      phone: '112',
      emergency: true,
    },
  ],
};

export function createMockSafetyRepository({ delay }: { delay: () => Promise<void> }) {
  let blocks: BlockOut[] = [];
  let seq = 0;
  let reports: {
    id: string;
    category: ReportCategory;
    targetKind: TargetKind;
    createdAt: string;
  }[] = [];
  const operations = new Map<string, unknown>();

  const repo: SafetyRepository & { reset(): void } = {
    source: 'mock',
    async getStatus() {
      await delay();
      return { suspended: false, restricted: [], policyVersion: 'demo' };
    },
    async getCenter() {
      await delay();
      return DEMO_CENTER;
    },
    async listBlocks() {
      await delay();
      return { items: [...blocks], nextCursor: null };
    },
    async block(target, operationId, name) {
      await delay();
      const known = operations.get(operationId) as BlockOut | undefined;
      if (known) return known;
      const source =
        target.kind === 'assignment_member'
          ? 'cupid_pair'
          : target.kind === 'match'
            ? 'connection'
            : 'recommendation';
      seq += 1;
      const block: BlockOut = {
        id: `demo-block-${seq}`,
        createdAt: new Date().toISOString(),
        person: { firstName: name ?? null },
        source,
      };
      blocks = [block, ...blocks];
      operations.set(operationId, block);
      return block;
    },
    async unblock(blockId) {
      await delay();
      blocks = blocks.filter((b) => b.id !== blockId);
    },
    async getCategories(): Promise<CategoryOut[]> {
      await delay();
      return CATEGORIES.map((id) => ({ id, targets: ALL }));
    },
    async report({ category, target, operationId }) {
      await delay();
      const known = operations.get(operationId) as { id: string } | undefined;
      if (known) return { id: known.id, status: 'received', createdAt: new Date().toISOString() };
      seq += 1;
      const entry = {
        id: `demo-report-${seq}`,
        category,
        targetKind: target.kind,
        createdAt: new Date().toISOString(),
      };
      reports = [entry, ...reports];
      operations.set(operationId, entry);
      return { id: entry.id, status: 'received', createdAt: entry.createdAt };
    },
    async listReports() {
      await delay();
      return {
        items: reports.map((r) => ({ ...r, status: 'received' as const })),
        nextCursor: null,
      };
    },
    async getMeasures() {
      await delay();
      return { items: [], hiddenPhotos: [], removedFields: [] };
    },
    async appeal(): Promise<AppealOut> {
      throw new SafetyError('measure_not_found');
    },
    reset() {
      blocks = [];
      reports = [];
      operations.clear();
    },
  };
  return repo;
}
