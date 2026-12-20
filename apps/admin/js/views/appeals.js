// @ts-check
import { get, post } from '../api.js';
import { badge, confirmDialog, dl, fmtDate, h, mount, shortId, table } from '../dom.js';
import { APPEAL_STATUSES, label } from '../labels.js';
import { actionButton, feedback, field, pager, select } from '../ui.js';

/** @param {string} s */
const appealBadge = (s) => badge(label.appeal(s), s === 'pending' || s === 'in_review' ? 'warn' : 'neutral');

/**
 * @param {import('../ui.js').Ctx} ctx
 * @param {HTMLElement} root
 * @param {URLSearchParams} params
 */
export async function appealsView(ctx, root, params) {
  const status = select([['', 'Todas'], ...Object.entries(APPEAL_STATUSES)], params.get('status') ?? 'pending');
  const form = h(
    'form',
    { class: 'filters', 'aria-label': 'Filtros de apelaciones' },
    field('ap-status', 'Estado', status),
    h('button', { type: 'submit', class: 'btn btn-primary', text: 'Filtrar' })
  );
  form.addEventListener('submit', (ev) => {
    ev.preventDefault();
    window.location.hash = `#/apelaciones?status=${encodeURIComponent(status.value)}`;
  });
  const list = pager({
    ctx,
    empty: 'No hay apelaciones con ese filtro.',
    fetchPage: (cursor) => get('/admin/appeals', { status: status.value, cursor, limit: 25 }),
    renderRows: (items) =>
      table(
        /** @type {[string, (r: any) => any][]} */ ([
          ['Apelación', (a) => h('a', { href: `#/apelaciones/${a.id}`, text: shortId(a.id) })],
          ['Estado', (a) => appealBadge(a.status)],
          ['Medida', (a) => label.action(a.measureKind)],
          ['Presentada', (a) => fmtDate(a.createdAt)],
          ['Resuelta', (a) => fmtDate(a.resolvedAt)],
        ]),
        items,
        'Apelaciones'
      ),
  });
  mount(root, h('h1', { text: 'Apelaciones' }), form, h('div', { 'aria-live': 'polite' }, list));
}

/**
 * @param {import('../ui.js').Ctx} ctx
 * @param {HTMLElement} root
 * @param {string} id
 */
export async function appealView(ctx, root, id) {
  const a = await get(`/admin/appeals/${id}`);
  const out = feedback();
  const open = a.status === 'pending' || a.status === 'in_review';
  const outcome = select([
    ['upheld', 'Estimar (se revoca la medida)'],
    ['rejected', 'Desestimar (la medida se mantiene)'],
  ], 'rejected');
  const note = h('textarea', { rows: '3', maxlength: '1000' });
  const resolve = open
    ? h(
        'section',
        { 'aria-labelledby': 'h-res' },
        h('h2', { id: 'h-res', text: 'Resolver' }),
        h('p', { class: 'hint', text: 'Idealmente la revisa una persona distinta de quien aplicó la medida; el servidor lo comprueba.' }),
        h(
          'div',
          { class: 'form' },
          field('res-outcome', 'Resultado', outcome),
          field('res-note', 'Nota de resolución (opcional)', note),
          actionButton(
            'Resolver apelación…',
            async () => {
              const ok = await confirmDialog({
                title: 'Confirmar resolución',
                lines: [h('p', { text: outcome.value === 'upheld' ? 'La apelación se estimará y la medida se revocará.' : 'La apelación se desestimará y la medida se mantendrá.' }), note.value.trim() ? h('p', { text: `Nota: ${note.value.trim()}` }) : null],
                confirmLabel: 'Confirmar resolución',
                danger: true,
              });
              if (!ok) return;
              try {
                await post(`/admin/appeals/${id}/resolve`, { outcome: outcome.value, note: note.value.trim() || null });
                ctx.reload();
              } catch (e) {
                out.fail(ctx, e);
              }
            },
            'btn btn-primary'
          ),
          out.node
        )
      )
    : null;
  mount(
    root,
    h('p', null, h('a', { href: '#/apelaciones', text: '← Apelaciones' })),
    h('h1', null, `Apelación ${shortId(a.id)} `, appealBadge(a.status)),
    dl([
      ['Medida apelada', label.action(a.measureKind)],
      ['Caso', a.caseId ? h('a', { href: `#/casos/${a.caseId}`, text: `Caso ${shortId(a.caseId)}` }) : null],
      ['Presentada', fmtDate(a.createdAt)],
      ['Resuelta', fmtDate(a.resolvedAt)],
      ['Revisión', a.reviewer ? `Cuenta ${shortId(a.reviewer)}` : null],
      ['Nota de resolución', a.resolutionNote],
    ]),
    h('section', { 'aria-labelledby': 'h-decl' }, h('h2', { id: 'h-decl', text: 'Declaración de la persona' }), a.statement ? h('p', { class: 'pre', text: a.statement }) : h('p', { class: 'empty', text: 'Sin declaración.' })),
    resolve
  );
}
