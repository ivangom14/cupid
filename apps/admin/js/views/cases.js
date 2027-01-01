// @ts-check
import { get } from '../api.js';
import { badge, fmtDate, h, mount, shortId, table } from '../dom.js';
import { CATEGORIES, PRIORITIES, STATUSES, label } from '../labels.js';
import { field, pager, select } from '../ui.js';

/** @param {number} p */
export function priorityBadge(p) {
  return badge(label.priority(p), p === 0 ? 'danger' : p === 1 ? 'warn' : 'neutral');
}

/** @param {string} s */
export function statusBadge(s) {
  return badge(label.status(s), s.startsWith('resolved') || s === 'closed' ? 'ok' : s === 'escalated' ? 'warn' : 'info');
}

/**
 * Antigüedad y aviso de retraso respecto al objetivo de primera revisión (provisional).
 * @param {any} c
 */
export function ageCell(c) {
  const age = c.ageHours < 48 ? `${c.ageHours} h` : `${Math.floor(c.ageHours / 24)} d`;
  return [age, c.overdue ? [' ', badge('Retrasado', 'danger')] : null];
}

/**
 * Tabla de casos (cola y ficha de cuenta).
 * @param {any[]} items
 * @param {string | null} meId
 * @param {string} caption
 */
export function casesTable(items, meId, caption) {
  return table(
    /** @type {[string, (r: any) => any][]} */ ([
      ['Caso', (c) => h('a', { href: `#/casos/${c.id}`, text: shortId(c.id) })],
      ['Prioridad', (c) => priorityBadge(c.priority)],
      ['Estado', (c) => statusBadge(c.status)],
      ['Categoría', (c) => [label.category(c.category), c.restricted ? [' ', badge('Restringido', 'danger')] : null, c.synthetic ? [' ', badge('Sintético', 'neutral')] : null]],
      ['Sujeto', (c) => label.subject(c.subjectKind)],
      ['Denuncias', (c) => String(c.reportCount)],
      ['Asignado', (c) => (c.assignee ? (c.assignee === meId ? 'Yo' : 'Otra persona') : 'Sin asignar')],
      ['Antigüedad', ageCell],
      ['Actualizado', (c) => fmtDate(c.updatedAt)],
    ]),
    items,
    caption
  );
}

/**
 * @param {import('../ui.js').Ctx} ctx
 * @param {HTMLElement} root
 * @param {URLSearchParams} params
 */
export async function casesView(ctx, root, params) {
  const val = (/** @type {string} */ k) => params.get(k) || '';
  const status = select([['', 'Todos'], ...Object.entries(STATUSES)], val('status'));
  const priority = select([['', 'Todas'], ...Object.entries(PRIORITIES).map(([k, t]) => /** @type {[string,string]} */ ([k, t]))], val('priority'));
  const category = select([['', 'Todas'], ...Object.entries(CATEGORIES)], val('category'));
  const assignee = select(
    [
      ['', 'Todos'],
      ['me', 'Asignados a mí'],
      ['none', 'Sin asignar'],
    ],
    val('assignee')
  );
  const restricted = select(
    [
      ['', 'Todos'],
      ['true', 'Solo restringidos'],
      ['false', 'Sin restringidos'],
    ],
    val('restricted')
  );
  const overdue = select(
    [
      ['', 'Todos'],
      ['true', 'Solo retrasados'],
    ],
    val('overdue')
  );
  const form = h(
    'form',
    { class: 'filters', 'aria-label': 'Filtros de la cola' },
    field('f-status', 'Estado', status),
    field('f-priority', 'Prioridad', priority),
    field('f-category', 'Categoría', category),
    field('f-assignee', 'Asignación', assignee),
    field('f-restricted', 'Restringidos', restricted),
    field('f-overdue', 'Plazo de revisión', overdue),
    h('div', { class: 'actions' }, h('button', { type: 'submit', class: 'btn btn-primary', text: 'Filtrar' }), h('a', { class: 'btn', href: '#/casos', text: 'Limpiar' }))
  );
  form.addEventListener('submit', (ev) => {
    ev.preventDefault();
    const q = new URLSearchParams();
    for (const [k, el] of Object.entries({ status, priority, category, assignee, restricted, overdue })) if (el.value) q.set(k, el.value);
    const target = `#/casos${q.toString() ? `?${q}` : ''}`;
    if (window.location.hash === target) ctx.reload();
    else window.location.hash = target;
  });
  const list = pager({
    ctx,
    empty: 'No hay casos con esos filtros.',
    fetchPage: (cursor) =>
      get('/admin/cases', {
        status: val('status'),
        priority: val('priority'),
        category: val('category'),
        assignee: val('assignee'),
        restricted: val('restricted'),
        overdue: val('overdue'),
        cursor,
        limit: 25,
      }),
    renderRows: (items) => casesTable(items, ctx.me.accountId, 'Cola de casos'),
  });
  mount(root, h('h1', { text: 'Cola de casos' }), form, h('div', { 'aria-live': 'polite' }, list));
}
