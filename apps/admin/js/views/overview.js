// @ts-check
import { get } from '../api.js';
import { h, mount, table } from '../dom.js';
import { PRIORITIES, STATUSES } from '../labels.js';

/**
 * @param {import('../ui.js').Ctx} ctx
 * @param {HTMLElement} root
 */
export async function overviewView(ctx, root) {
  const data = await get('/admin/overview');
  /** @param {string} q */
  const link = (q) => `#/casos?${q}`;
  const byStatus = Object.entries(STATUSES).map(([k, text]) => [text, data.casesByStatus[k] || 0, link(`status=${k}`)]);
  const byPriority = Object.entries(PRIORITIES).map(([k, text]) => [text, data.openByPriority[k] || 0, link(`priority=${k}`)]);
  const late = Object.entries(PRIORITIES).map(([k, text]) => [text, data.overdueByPriority[k] || 0, link(`priority=${k}&overdue=true`)]);
  /** @type {[string, number, string][]} */
  const queues = [
    ['Casos sin asignar', data.unassigned, link('assignee=none')],
    ['Casos asignados a mí', data.assignedToMe, link('assignee=me')],
    ['Apelaciones pendientes', data.pendingAppeals, '#/apelaciones'],
    ['Fotos por revisar', data.photosToReview, '#/fotos'],
  ];
  const cols = /** @type {[string, (r: any) => any][]} */ ([
    ['Concepto', (r) => h('a', { href: r[2], text: r[0] })],
    ['Total', (r) => String(r[1])],
  ]);
  mount(
    root,
    h('h1', { text: 'Resumen' }),
    h('p', { class: 'lead', text: 'Trabajo pendiente. Una denuncia no es una infracción: nada se sanciona automáticamente.' }),
    h('section', { 'aria-labelledby': 'h-colas' }, h('h2', { id: 'h-colas', text: 'Colas' }), table(cols, queues, 'Colas de trabajo')),
    h('section', { 'aria-labelledby': 'h-estado' }, h('h2', { id: 'h-estado', text: 'Casos por estado' }), table(cols, byStatus, 'Casos por estado')),
    h('section', { 'aria-labelledby': 'h-prio' }, h('h2', { id: 'h-prio', text: 'Casos abiertos por prioridad' }), table(cols, byPriority, 'Casos abiertos por prioridad')),
    h(
      'section',
      { 'aria-labelledby': 'h-tarde' },
      h('h2', { id: 'h-tarde', text: 'Casos retrasados (sin primera revisión a tiempo)' }),
      h('p', { class: 'hint', text: 'Objetivos provisionales: crítica 4 h, alta 24 h, normal 72 h, baja 168 h.' }),
      table(cols, late, 'Casos retrasados por prioridad')
    )
  );
}
