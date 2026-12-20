// @ts-check
import { get } from '../api.js';
import { badge, fmtDate, h, mount, shortId, table } from '../dom.js';
import { field, pager } from '../ui.js';

/**
 * Auditoría paginada, de solo lectura y sin exportación.
 * @param {import('../ui.js').Ctx} ctx
 * @param {HTMLElement} root
 * @param {URLSearchParams} params
 */
export async function auditView(ctx, root, params) {
  const resource = h('input', { type: 'text', autocomplete: 'off', value: params.get('resource') || '' });
  const actor = h('input', { type: 'text', autocomplete: 'off', value: params.get('actor') || '' });
  const form = h(
    'form',
    { class: 'filters', 'aria-label': 'Filtros de auditoría' },
    field('au-resource', 'Recurso (tipo o tipo:id)', resource),
    field('au-actor', 'Autoría (id de cuenta)', actor),
    h('button', { type: 'submit', class: 'btn btn-primary', text: 'Filtrar' })
  );
  form.addEventListener('submit', (ev) => {
    ev.preventDefault();
    const q = new URLSearchParams();
    if (resource.value.trim()) q.set('resource', resource.value.trim());
    if (actor.value.trim()) q.set('actor', actor.value.trim());
    const target = `#/auditoria${q.toString() ? `?${q}` : ''}`;
    if (window.location.hash === target) ctx.reload();
    else window.location.hash = target;
  });
  const list = pager({
    ctx,
    empty: 'No hay entradas de auditoría con esos filtros.',
    fetchPage: (cursor) => get('/admin/audit', { resource: params.get('resource'), actor: params.get('actor'), cursor, limit: 50 }),
    renderRows: (items) =>
      table(
        /** @type {[string, (r: any) => any][]} */ ([
          ['Nº', (e) => String(e.id)],
          ['Fecha', (e) => fmtDate(e.occurredAt)],
          ['Autoría', (e) => (e.actor ? `${e.actorKind} ${shortId(e.actor)}` : e.actorKind)],
          ['Acción', (e) => e.action],
          ['Recurso', (e) => `${e.resourceKind}${e.resourceId ? `:${e.resourceId.length > 12 ? shortId(e.resourceId) : e.resourceId}` : ''}`],
          ['Motivo', (e) => e.reason || '—'],
          ['Resultado', (e) => badge(e.result, e.result === 'ok' || e.result === 'success' ? 'ok' : 'warn')],
        ]),
        items,
        'Registro de auditoría'
      ),
  });
  mount(root, h('h1', { text: 'Auditoría' }), h('p', { class: 'lead', text: 'Registro encadenado e inalterable, solo lectura. No se exporta.' }), form, h('div', { 'aria-live': 'polite' }, list));
}
