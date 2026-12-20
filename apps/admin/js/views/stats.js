// @ts-check
import { get } from '../api.js';
import { fmtDuration, h, mount, table } from '../dom.js';
import { ACTION_KINDS, CATEGORIES } from '../labels.js';
import { field, select } from '../ui.js';

/**
 * Estadísticas en tablas simples. Distingue denuncias recibidas, infracciones confirmadas y medidas.
 * @param {import('../ui.js').Ctx} ctx
 * @param {HTMLElement} root
 * @param {URLSearchParams} params
 */
export async function statsView(ctx, root, params) {
  const days = params.get('days') || '30';
  const synthetic = params.get('includeSynthetic') === 'true';
  const s = await get('/admin/stats', { days, includeSynthetic: synthetic ? 'true' : 'false' });
  const daysSel = select([['7', '7 días'], ['30', '30 días'], ['90', '90 días'], ['365', '365 días']], days);
  const syn = h('input', { type: 'checkbox', id: 'st-syn' });
  syn.checked = synthetic;
  const form = h(
    'form',
    { class: 'filters', 'aria-label': 'Ventana de estadísticas' },
    field('st-days', 'Ventana', daysSel),
    h('div', { class: 'field field-inline' }, syn, h('label', { for: 'st-syn', text: 'Incluir datos sintéticos (desarrollo)' })),
    h('button', { type: 'submit', class: 'btn btn-primary', text: 'Actualizar' })
  );
  form.addEventListener('submit', (ev) => {
    ev.preventDefault();
    window.location.hash = `#/estadisticas?days=${daysSel.value}&includeSynthetic=${syn.checked}`;
  });
  /** @type {[string, (r: any) => any][]} */
  const two = [
    ['Concepto', (r) => r[0]],
    ['Valor', (r) => String(r[1])],
  ];
  /** @param {Record<string, number>} rec @param {Record<string,string>} names */
  const rows = (rec, names) => Object.entries(rec).map(([k, v]) => [names[k] || k, v]);
  mount(
    root,
    h('h1', { text: 'Estadísticas' }),
    h('p', { class: 'lead', text: `Últimos ${s.windowDays} días. Una denuncia no es una infracción y una medida no es una denuncia: se cuentan por separado.` }),
    form,
    h('section', { 'aria-labelledby': 'h-den' }, h('h2', { id: 'h-den', text: 'Denuncias recibidas' }), table(two, [['Denuncias recibidas', s.reportsReceived], ...rows(s.reportsByCategory, CATEGORIES)], 'Denuncias recibidas')),
    h(
      'section',
      { 'aria-labelledby': 'h-casos' },
      h('h2', { id: 'h-casos', text: 'Casos e infracciones confirmadas' }),
      table(
        two,
        [
          ['Casos abiertos', s.casesOpen],
          ['Casos resueltos', s.casesResolved],
          ['Infracciones confirmadas', s.confirmedInfractions],
          ['Tiempo medio hasta la primera revisión', fmtDuration(s.secondsToFirstReviewAvg)],
          ['Tiempo medio hasta la resolución', fmtDuration(s.secondsToResolutionAvg)],
        ],
        'Casos e infracciones confirmadas'
      )
    ),
    h(
      'section',
      { 'aria-labelledby': 'h-med' },
      h('h2', { id: 'h-med', text: 'Medidas' }),
      table(
        two,
        [
          ['Medidas aplicadas (total)', s.measuresApplicationsTotal],
          ...rows(s.measuresApplied, ACTION_KINDS),
          ['Medidas revocadas', s.measuresRevoked],
          ['Restricciones activas ahora', s.activeRestrictions],
          ['Cuentas con medidas reiteradas', s.accountsWithRepeatMeasures],
          ['Fotos retiradas', s.photosRemoved],
        ],
        'Medidas'
      )
    ),
    h('section', { 'aria-labelledby': 'h-ap' }, h('h2', { id: 'h-ap', text: 'Apelaciones' }), table(two, [['Apelaciones', s.appeals], ['Estimadas', s.appealsUpheld]], 'Apelaciones'))
  );
}
