// @ts-check
import { get } from '../api.js';
import { badge, dl, fmtDate, h, mount, renderValue, shortId, table } from '../dom.js';
import { label } from '../labels.js';
import { field } from '../ui.js';
import { casesTable } from './cases.js';

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/**
 * Cuenta: solo se llega por enlace desde un caso o apelación, o escribiendo un id.
 * No hay buscador ni listado de personas.
 * @param {import('../ui.js').Ctx} ctx
 * @param {HTMLElement} root
 * @param {string | null} id
 */
export async function accountView(ctx, root, id) {
  const input = h('input', { type: 'text', autocomplete: 'off', spellcheck: 'false', placeholder: 'xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx' });
  const form = h(
    'form',
    { class: 'form-row', 'aria-label': 'Abrir cuenta por id' },
    field('acc-id', 'Id de cuenta', input, 'Se accede por enlace desde un caso o una apelación. Cada consulta queda auditada.'),
    h('button', { type: 'submit', class: 'btn btn-primary', text: 'Abrir' })
  );
  const errorSlot = h('div', { 'aria-live': 'polite' });
  form.addEventListener('submit', (ev) => {
    ev.preventDefault();
    const v = input.value.trim();
    if (!UUID.test(v)) {
      errorSlot.replaceChildren(h('p', { class: 'notice notice-danger', role: 'alert', text: 'El id de cuenta no tiene un formato válido.' }));
      return;
    }
    window.location.hash = `#/cuenta/${v}`;
  });
  if (!id) {
    mount(root, h('h1', { text: 'Cuenta' }), form, errorSlot);
    return;
  }
  const a = await get(`/admin/accounts/${id}`);
  mount(
    root,
    h('h1', { text: `Cuenta ${shortId(a.accountId)}` }),
    form,
    errorSlot,
    h('section', { 'aria-labelledby': 'h-est' }, h('h2', { id: 'h-est', text: 'Estado' }), dl([['Id', a.accountId], ['Estado', a.status]])),
    h(
      'section',
      { 'aria-labelledby': 'h-hist-c' },
      h('h2', { id: 'h-hist-c', text: 'Denuncias y bloqueos (solo recuentos)' }),
      dl([
        [
          'Denuncias recibidas',
          Object.keys(a.reportsReceivedByCategory).length
            ? Object.entries(a.reportsReceivedByCategory).map(([k, n]) => `${label.category(k)}: ${n}`).join(' · ')
            : 'Ninguna',
        ],
        ['Denuncias hechas', String(a.reportsMade)],
        ['Bloqueos hechos (en vigor)', String(a.blocksMade)],
        ['Bloqueos recibidos (en vigor)', String(a.blocksReceived)],
      ])
    ),
    h(
      'section',
      { 'aria-labelledby': 'h-rest' },
      h('h2', { id: 'h-rest', text: `Restricciones activas (${a.restrictions.length})` }),
      a.restrictions.length ? h('ul', { class: 'cards' }, a.restrictions.map((/** @type {any} */ r) => h('li', { class: 'card' }, renderValue(r)))) : h('p', { class: 'empty', text: 'Sin restricciones activas.' })
    ),
    h(
      'section',
      { 'aria-labelledby': 'h-med' },
      h('h2', { id: 'h-med', text: `Medidas (${a.measures.length})` }),
      table(
        /** @type {[string, (r: any) => any][]} */ ([
          ['Medida', (m) => label.action(m.kind)],
          ['Estado', (m) => badge(label.actionStatus(m.status), m.status === 'active' ? 'warn' : 'neutral')],
          ['Motivo', (m) => label.category(m.reasonCode)],
          ['Desde', (m) => fmtDate(m.startsAt)],
          ['Hasta', (m) => (m.endsAt ? fmtDate(m.endsAt) : 'Sin fin')],
        ]),
        a.measures,
        'Medidas de la cuenta'
      )
    ),
    h('section', { 'aria-labelledby': 'h-cas' }, h('h2', { id: 'h-cas', text: `Casos (${a.cases.length})` }), casesTable(a.cases, ctx.me.accountId, 'Casos de la cuenta'))
  );
}
