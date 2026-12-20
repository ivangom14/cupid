// @ts-check
// Construcción del DOM sin innerHTML: todo texto de la API entra por textContent / createTextNode.

/** @typedef {string | number | boolean | null | undefined | Node | Array<any>} Child */

/**
 * Crea un elemento. `props`: class, text, dataset, on<Evento>, aria-*, y el resto como atributos
 * (los booleanos true/false se tratan como presencia/ausencia). Nunca interpreta HTML.
 * @template {keyof HTMLElementTagNameMap} K
 * @param {K} tag
 * @param {Record<string, any> | null} [props]
 * @param {...Child} children
 * @returns {HTMLElementTagNameMap[K]}
 */
export function h(tag, props, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (value === undefined || value === null || value === false) continue;
    if (key === 'class') node.className = value;
    else if (key === 'text') node.textContent = String(value);
    else if (key.startsWith('on') && typeof value === 'function') {
      node.addEventListener(key.slice(2).toLowerCase(), value);
    } else if (key === 'value') /** @type {any} */ (node).value = value;
    else node.setAttribute(key, value === true ? '' : String(value));
  }
  append(node, children);
  return node;
}

/**
 * @param {Node} parent
 * @param {Child[]} children
 */
export function append(parent, children) {
  for (const child of children) {
    if (child === null || child === undefined || child === false || child === true) continue;
    if (Array.isArray(child)) append(parent, child);
    else if (child instanceof Node) parent.appendChild(child);
    else parent.appendChild(document.createTextNode(String(child)));
  }
}

/**
 * @param {Element} root
 * @param {...Child} children
 */
export function mount(root, ...children) {
  root.replaceChildren();
  append(root, children);
}

// ---------------------------------------------------------------- blobs (fotos bajo demanda)
/** @type {string[]} */
let blobUrls = [];

/** @param {Blob} blob */
export function blobUrl(blob) {
  const url = URL.createObjectURL(blob);
  blobUrls.push(url);
  return url;
}

/** Libera las URL de fotos al cambiar de pantalla: la imagen no sobrevive a la vista. */
export function releaseBlobs() {
  for (const url of blobUrls) URL.revokeObjectURL(url);
  blobUrls = [];
}

// ---------------------------------------------------------------- formato
const dateFmt = new Intl.DateTimeFormat('es-ES', { dateStyle: 'medium', timeStyle: 'short' });

/** @param {string | null | undefined} iso */
export function fmtDate(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? '—' : dateFmt.format(d);
}

/** @param {string | null | undefined} id */
export function shortId(id) {
  return id ? id.slice(0, 8) : '—';
}

/** @param {number | null | undefined} seconds */
export function fmtDuration(seconds) {
  if (seconds === null || seconds === undefined) return '—';
  if (seconds < 3600) return `${Math.round(seconds / 60)} min`;
  if (seconds < 172800) return `${(seconds / 3600).toFixed(1)} h`;
  return `${(seconds / 86400).toFixed(1)} d`;
}

// ---------------------------------------------------------------- componentes
/**
 * @param {string} text
 * @param {'neutral'|'info'|'warn'|'danger'|'ok'} [tone]
 */
export function badge(text, tone = 'neutral') {
  return h('span', { class: `badge badge-${tone}`, text });
}

/**
 * @param {string} text
 * @param {'info'|'warn'|'danger'|'ok'} [tone]
 */
export function notice(text, tone = 'info') {
  return h('p', { class: `notice notice-${tone}`, role: tone === 'danger' ? 'alert' : 'status', text });
}

/**
 * Tabla simple. `columns`: [encabezado, función que devuelve el contenido de la celda].
 * @template T
 * @param {[string, (row: T) => Child][]} columns
 * @param {T[]} rows
 * @param {string} caption
 */
export function table(columns, rows, caption) {
  return h(
    'div',
    { class: 'table-wrap', role: 'region', 'aria-label': caption, tabindex: '0' },
    h(
      'table',
      null,
      h('caption', { class: 'sr-only', text: caption }),
      h('thead', null, h('tr', null, columns.map(([title]) => h('th', { scope: 'col', text: title })))),
      h('tbody', null, rows.map((row) => h('tr', null, columns.map(([, cell]) => h('td', null, cell(row))))))
    )
  );
}

/**
 * Lista de definiciones a partir de pares.
 * @param {[string, Child][]} pairs
 */
export function dl(pairs) {
  return h(
    'dl',
    { class: 'facts' },
    pairs.map(([k, v]) => [h('dt', { text: k }), h('dd', null, v === null || v === undefined || v === '' ? '—' : v)])
  );
}

/**
 * Representa un valor JSON arbitrario (perfil mínimo, contenido de evidencia) solo con texto.
 * @param {any} value
 * @param {number} [depth]
 * @returns {Node}
 */
export function renderValue(value, depth = 0) {
  if (value === null || value === undefined) return document.createTextNode('—');
  if (typeof value !== 'object') return document.createTextNode(String(value));
  if (depth > 4) return document.createTextNode('…');
  if (Array.isArray(value)) {
    if (value.length === 0) return document.createTextNode('—');
    return h('ul', { class: 'plain' }, value.map((v) => h('li', null, renderValue(v, depth + 1))));
  }
  const entries = Object.entries(value);
  if (entries.length === 0) return document.createTextNode('—');
  return dl(entries.map(([k, v]) => [k, renderValue(v, depth + 1)]));
}

/**
 * Diálogo de confirmación explícita (elemento <dialog> nativo: foco atrapado, Esc cancela).
 * @param {{title: string, lines?: Child[], confirmLabel: string, danger?: boolean}} opts
 * @returns {Promise<boolean>}
 */
export function confirmDialog({ title, lines = [], confirmLabel, danger = false }) {
  return new Promise((resolve) => {
    const dialog = h('dialog', { class: 'dialog', 'aria-labelledby': 'dialog-title' });
    const cancel = h('button', { type: 'button', class: 'btn', text: 'Cancelar', onClick: () => dialog.close('cancel') });
    const ok = h('button', {
      type: 'button',
      class: danger ? 'btn btn-danger' : 'btn btn-primary',
      text: confirmLabel,
      onClick: () => dialog.close('ok'),
    });
    append(dialog, [
      h('h2', { id: 'dialog-title', text: title }),
      h('div', { class: 'dialog-body' }, lines),
      h('div', { class: 'actions' }, cancel, ok),
    ]);
    dialog.addEventListener('close', () => {
      const accepted = dialog.returnValue === 'ok';
      dialog.remove();
      resolve(accepted);
    });
    document.body.appendChild(dialog);
    dialog.showModal();
    cancel.focus();
  });
}
