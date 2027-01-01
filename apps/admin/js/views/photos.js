// @ts-check
import { get, post } from '../api.js';
import { fmtDate, h, mount, notice, shortId } from '../dom.js';
import { WITHHELD_TEXT } from '../labels.js';
import { actionButton, feedback, pager } from '../ui.js';
import { photoBox } from './case.js';

/**
 * Cola de revisión de fotos (política de publicación, ADR 0023). La imagen solo se pide a demanda.
 * @param {import('../ui.js').Ctx} ctx
 * @param {HTMLElement} root
 */
export async function photosView(ctx, root) {
  const list = pager({
    ctx,
    empty: 'No hay fotos pendientes de revisión.',
    fetchPage: (cursor) => get('/admin/photos/review', { cursor, limit: 20 }),
    renderRows: (items) => h('ul', { class: 'cards' }, items.map((p) => photoCard(ctx, p))),
  });
  mount(
    root,
    h('h1', { text: 'Revisión de fotos' }),
    h('p', { class: 'lead', text: 'Las fotos no se cargan hasta pulsar «Mostrar foto». Cada visualización y decisión queda auditada.' }),
    h('div', { 'aria-live': 'polite' }, list)
  );
}

/**
 * @param {import('../ui.js').Ctx} ctx
 * @param {any} p
 */
function photoCard(ctx, p) {
  const out = feedback();
  /** @param {'approved'|'rejected'|'needs_review'} status @param {string} text @param {string} cls */
  const decide = (status, text, cls) =>
    actionButton(
      text,
      async () => {
        try {
          const r = await post(`/admin/photos/${p.photoId}/review`, { status });
          out.ok(`Decisión registrada: ${r.status === 'approved' ? 'aprobada' : r.status === 'rejected' ? 'rechazada' : 'necesita revisión'}.`);
        } catch (e) {
          out.fail(ctx, e);
        }
      },
      cls
    );
  return h(
    'li',
    { class: 'card' },
    h('p', { class: 'card-title', text: `Foto ${shortId(p.photoId)}${p.position === null || p.position === undefined ? '' : ` · posición ${p.position + 1}`}` }),
    h('p', { class: 'meta', text: `Subida: ${fmtDate(p.createdAt)}` }),
    p.withheld ? notice(WITHHELD_TEXT, 'danger') : photoBox(ctx, `/admin/photos/${p.photoId}/image`, true),
    h('div', { class: 'actions' }, p.withheld ? null : decide('approved', 'Aprobar', 'btn btn-primary'), decide('rejected', 'Rechazar', 'btn btn-danger'), decide('needs_review', 'Dejar en revisión', 'btn')),
    out.node
  );
}
