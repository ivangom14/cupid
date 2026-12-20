// @ts-check
// Piezas de interfaz compartidas por las vistas.

import { ApiError } from './api.js';
import { h, notice } from './dom.js';

/**
 * @typedef {Object} Ctx
 * @property {{accountId: string, roles: string[], permissions: string[], reauthWindowMinutes: number}} me
 * @property {(permission: string) => boolean} can
 * @property {() => void} relogin  cierra la sesión y muestra el inicio de sesión (reautenticación)
 * @property {() => void} reload   vuelve a pintar la ruta actual
 */

/**
 * Muestra un error de la API con la acción adecuada (recargar, volver a iniciar sesión).
 * @param {Ctx} ctx
 * @param {unknown} err
 * @returns {HTMLElement}
 */
export function errorNode(ctx, err) {
  const api = err instanceof ApiError ? err : new ApiError(0, null, 'error');
  const box = h('div', { class: 'error-box' }, notice(api.friendly, 'danger'));
  if (api.code === 'reauthentication_required') {
    box.appendChild(h('button', { type: 'button', class: 'btn btn-primary', text: 'Volver a iniciar sesión', onClick: ctx.relogin }));
  } else if (api.status === 409 || api.status === 0) {
    box.appendChild(h('button', { type: 'button', class: 'btn', text: 'Recargar', onClick: ctx.reload }));
  }
  return box;
}

/**
 * Hueco para mensajes de resultado de una acción (se anuncia a lectores de pantalla).
 * @returns {{node: HTMLElement, ok: (m: string) => void, fail: (ctx: Ctx, e: unknown) => void, clear: () => void}}
 */
export function feedback() {
  const node = h('div', { class: 'feedback', 'aria-live': 'polite' });
  return {
    node,
    ok: (m) => node.replaceChildren(notice(m, 'ok')),
    fail: (ctx, e) => node.replaceChildren(errorNode(ctx, e)),
    clear: () => node.replaceChildren(),
  };
}

/**
 * Botón que ejecuta una acción asíncrona sin permitir dobles envíos.
 * @param {string} text
 * @param {() => Promise<void>} run
 * @param {string} [cls]
 */
export function actionButton(text, run, cls = 'btn') {
  const btn = h('button', { type: 'button', class: cls, text });
  btn.addEventListener('click', async () => {
    btn.disabled = true;
    try {
      await run();
    } finally {
      btn.disabled = false;
    }
  });
  return btn;
}

/**
 * Campo de formulario con etiqueta asociada.
 * @param {string} id
 * @param {string} text
 * @param {HTMLElement} control
 * @param {string} [hint]
 */
export function field(id, text, control, hint) {
  control.id = id;
  if (hint) control.setAttribute('aria-describedby', `${id}-hint`);
  return h('div', { class: 'field' }, h('label', { for: id, text }), control, hint ? h('p', { class: 'hint', id: `${id}-hint`, text: hint }) : null);
}

/**
 * @param {[string, string][]} options  [valor, texto]
 * @param {string} [selected]
 */
export function select(options, selected) {
  const sel = h('select', null, options.map(([v, t]) => h('option', { value: v, text: t })));
  if (selected !== undefined) sel.value = selected;
  return sel;
}

/** Paginación por cursor: carga la primera página y añade «Cargar más».
 * @template T
 * @param {{ fetchPage: (cursor: string | null) => Promise<{items: T[], nextCursor: string | null}>, renderRows: (items: T[]) => Node, ctx: Ctx, empty: string }} o
 */
export function pager(o) {
  const host = h('div', { class: 'pager' });
  const more = h('div', { class: 'pager-more' });
  const body = h('div');
  host.append(body, more);
  /** @type {T[]} */
  const all = [];
  /** @param {string | null} cursor */
  async function load(cursor) {
    more.replaceChildren();
    try {
      const page = await o.fetchPage(cursor);
      all.push(...page.items);
      if (all.length === 0) {
        body.replaceChildren(h('p', { class: 'empty', text: o.empty }));
        return;
      }
      body.replaceChildren(o.renderRows(all));
      if (page.nextCursor) {
        const next = page.nextCursor;
        const btn = h('button', { type: 'button', class: 'btn', text: 'Cargar más' });
        btn.addEventListener('click', () => {
          btn.disabled = true;
          load(next);
        });
        more.appendChild(btn);
      }
    } catch (e) {
      more.replaceChildren(errorNode(o.ctx, e));
    }
  }
  load(null);
  return host;
}
