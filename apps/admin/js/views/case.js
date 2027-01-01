// @ts-check
import { ApiError, get, post, request } from '../api.js';
import { badge, blobUrl, confirmDialog, dl, fmtDate, h, mount, notice, renderValue, shortId, table } from '../dom.js';
import { ACTION_KINDS, CATEGORIES, STATUSES, WITHHELD_TEXT, label } from '../labels.js';
import { actionButton, errorNode, feedback, field, select } from '../ui.js';
import { ageCell, priorityBadge, statusBadge } from './cases.js';

/** Espejo de las transiciones del servidor (`domain/cases.py`); el servidor es quien decide. */
const TRANSITIONS = /** @type {[string, string, string][]} */ ([
  ['open', 'in_review', 'case.transition'],
  ['open', 'escalated', 'case.transition'],
  ['in_review', 'awaiting_info', 'case.transition'],
  ['in_review', 'escalated', 'case.transition'],
  ['in_review', 'resolved_no_violation', 'case.transition'],
  ['in_review', 'resolved_actioned', 'case.transition'],
  ['awaiting_info', 'in_review', 'case.transition'],
  ['awaiting_info', 'escalated', 'case.transition'],
  ['escalated', 'in_review', 'case.reopen'],
  ['resolved_no_violation', 'closed', 'case.transition'],
  ['resolved_actioned', 'closed', 'case.transition'],
  ['resolved_no_violation', 'in_review', 'case.reopen'],
  ['resolved_actioned', 'in_review', 'case.reopen'],
]);
const TIMED = new Set(['suspension_temporary', 'restrict_publish', 'restrict_evaluate', 'restrict_discover', 'restrict_contact']);

/** @param {string | null | undefined} id */
const accountLink = (id) => (id ? h('a', { href: `#/cuenta/${id}`, text: `Cuenta ${shortId(id)}` }) : '—');

/**
 * @param {import('../ui.js').Ctx} ctx
 * @param {HTMLElement} root
 * @param {string} caseId
 */
export async function caseView(ctx, root, caseId) {
  const detail = await get(`/admin/cases/${caseId}`);
  const c = detail.case;
  const out = feedback();
  /** @param {string} text */
  const done = async (text) => {
    ctx.reload();
    void text;
  };

  // ------------------------------------------------------------ cabecera
  const header = h(
    'header',
    { class: 'page-head' },
    h('p', null, h('a', { href: '#/casos', text: '← Cola de casos' })),
    h('h1', null, `Caso ${shortId(c.id)} `, priorityBadge(c.priority), ' ', statusBadge(c.status)),
    c.restricted
      ? notice('Caso restringido: contiene material especialmente sensible (por ejemplo, sospecha de menor). Accede solo si es imprescindible; cada consulta queda auditada.', 'danger')
      : null,
    detail.contentWithheld ? notice(WITHHELD_TEXT, 'danger') : null,
    c.synthetic ? notice('Caso sintético de desarrollo.', 'info') : null
  );

  const summary = h(
    'section',
    { 'aria-labelledby': 'h-resumen' },
    h('h2', { id: 'h-resumen', text: 'Resumen' }),
    dl([
      ['Categoría', label.category(c.category)],
      ['Sujeto', label.subject(c.subjectKind)],
      ['Denuncias', String(c.reportCount)],
      ['Asignado', c.assignee ? (c.assignee === ctx.me.accountId ? 'Yo' : `Cuenta ${shortId(c.assignee)}`) : 'Sin asignar'],
      ['Decisión registrada', c.decision ? label.action(c.decision) : null],
      ['Versión', String(c.version)],
      ['Antigüedad', h('span', null, ageCell(c))],
      ['Objetivo de primera revisión', fmtDate(c.dueAt)],
      ['Justificación de la resolución', detail.resolutionJustification],
      ['Creado', fmtDate(c.createdAt)],
      ['Actualizado', fmtDate(c.updatedAt)],
      ['Persona denunciada', accountLink(detail.subject.accountId)],
    ])
  );

  // ------------------------------------------------------------ asignación y estado
  const assignRow = h('div', { class: 'actions' });
  if (ctx.can('case.assign') && c.assignee !== ctx.me.accountId) {
    assignRow.appendChild(
      actionButton('Asignármelo', async () => {
        try {
          await post(`/admin/cases/${caseId}/assign`, { assignee: 'me' });
          await done('asignado');
        } catch (e) {
          out.fail(ctx, e);
        }
      })
    );
  }
  if (ctx.can('case.reassign')) {
    const input = h('input', { type: 'text', autocomplete: 'off', placeholder: 'Id de cuenta' });
    assignRow.append(
      field('assign-other', 'Reasignar a (id de cuenta)', input),
      actionButton('Reasignar', async () => {
        if (!input.value.trim()) return;
        try {
          await post(`/admin/cases/${caseId}/assign`, { assignee: input.value.trim() });
          await done('reasignado');
        } catch (e) {
          out.fail(ctx, e);
        }
      })
    );
  }

  const allowed = TRANSITIONS.filter(([from, , p]) => from === c.status && ctx.can(p));
  const transition = allowed.length
    ? (() => {
        const to = select(allowed.map(([, t]) => /** @type {[string,string]} */ ([t, STATUSES[/** @type {keyof typeof STATUSES} */ (t)]])));
        const reason = h('input', { type: 'text', maxlength: '500', autocomplete: 'off' });
        const why = h('textarea', { rows: '2', maxlength: '1000' });
        const whyField = field('t-why', 'Justificación interna (obligatoria al resolver)', why, 'Entre 10 y 1000 caracteres. No la ve la persona afectada.');
        const resolving = () => to.value.startsWith('resolved_');
        const syncWhy = () => {
          whyField.hidden = !resolving();
        };
        to.addEventListener('change', syncWhy);
        syncWhy();
        const hint = 'Resolver exige una decisión registrada coherente: antes aplica una medida o «Sin infracción».';
        return h(
          'div',
          { class: 'form-row' },
          field('t-to', 'Pasar a', to, hint),
          field('t-reason', 'Motivo (opcional)', reason),
          whyField,
          actionButton(
            'Cambiar estado',
            async () => {
              if (resolving() && why.value.trim().length < 10) {
                out.fail(ctx, new ApiError(422, null, 'Escribe la justificación interna (al menos 10 caracteres).'));
                return;
              }
              try {
                await post(`/admin/cases/${caseId}/transition`, { to: to.value, expectedVersion: c.version, reason: reason.value.trim() || null, resolutionJustification: resolving() ? why.value.trim() : null });
                await done('estado');
              } catch (e) {
                out.fail(ctx, e);
              }
            },
            'btn btn-primary'
          )
        );
      })()
    : h('p', { class: 'hint', text: 'No hay transiciones disponibles para tu rol desde este estado.' });

  const workflow = h('section', { 'aria-labelledby': 'h-flujo' }, h('h2', { id: 'h-flujo', text: 'Asignación y estado' }), assignRow, transition, out.node);

  // ------------------------------------------------------------ denuncias
  const reports = h(
    'section',
    { 'aria-labelledby': 'h-denuncias' },
    h('h2', { id: 'h-denuncias', text: `Denuncias (${detail.reports.length})` }),
    h('p', { class: 'hint', text: 'Las personas denunciantes se muestran con seudónimo. Denunciar no es una infracción.' }),
    table(
      /** @type {[string, (r: any) => any][]} */ ([
        ['Denunciante', (r) => r.reporter],
        ['Categoría', (r) => label.category(r.category)],
        ['Descripción', (r) => r.description || '—'],
        ['Señales', (r) => (r.signals.length ? r.signals.join(', ') : '—')],
        ['Fecha', (r) => fmtDate(r.createdAt)],
      ]),
      detail.reports,
      'Denuncias del caso'
    )
  );

  // ------------------------------------------------------------ sujeto
  const s = detail.subject;
  const subject = h(
    'section',
    { 'aria-labelledby': 'h-sujeto' },
    h('h2', { id: 'h-sujeto', text: 'Persona denunciada (vista mínima)' }),
    dl([
      ['Cuenta', accountLink(s.accountId)],
      ['Estado de la cuenta', s.accountStatus],
      ['Restricciones activas', s.activeRestrictions.length ? s.activeRestrictions.join(', ') : 'Ninguna'],
      ['Perfil', s.profile ? renderValue(s.profile) : 'No disponible'],
    ])
  );

  // ------------------------------------------------------------ evidencias
  const evidence = h(
    'section',
    { 'aria-labelledby': 'h-evidencias' },
    h('h2', { id: 'h-evidencias', text: `Evidencias (${detail.evidence.length})` }),
    h('p', { class: 'hint', text: 'Cada consulta de una evidencia queda auditada. Las fotos no se cargan hasta que lo pides.' }),
    h('ul', { class: 'cards' }, detail.evidence.map((/** @type {any} */ ev) => evidenceCard(ctx, c, ev)))
  );

  // ------------------------------------------------------------ medidas
  const actionsList = h(
    'section',
    { 'aria-labelledby': 'h-medidas' },
    h('h2', { id: 'h-medidas', text: `Medidas (${detail.actions.length})` }),
    detail.actions.length ? h('ul', { class: 'cards' }, detail.actions.map((/** @type {any} */ a) => actionCard(ctx, a))) : h('p', { class: 'empty', text: 'Ninguna medida aplicada.' })
  );

  const appeals = detail.appeals.length
    ? h(
        'section',
        { 'aria-labelledby': 'h-apel' },
        h('h2', { id: 'h-apel', text: 'Apelaciones' }),
        h('ul', { class: 'plain' }, detail.appeals.map((/** @type {any} */ a) => h('li', null, h('a', { href: `#/apelaciones/${a.id}`, text: `Apelación ${shortId(a.id)}` }), ` · ${label.appeal(a.status)} · ${fmtDate(a.createdAt)}`)))
      )
    : null;

  // ------------------------------------------------------------ historial y notas
  const history = h(
    'section',
    { 'aria-labelledby': 'h-hist' },
    h('h2', { id: 'h-hist', text: 'Historial' }),
    table(
      /** @type {[string, (r: any) => any][]} */ ([
        ['Fecha', (e) => fmtDate(e.occurredAt)],
        ['Evento', (e) => label.event(e.kind)],
        ['Cambio', (e) => (e.fromStatus || e.toStatus ? `${e.fromStatus ? label.status(e.fromStatus) : '—'} → ${e.toStatus ? label.status(e.toStatus) : '—'}` : '—')],
        ['Autoría', (e) => (e.actor ? `Cuenta ${shortId(e.actor)}` : 'Sistema')],
      ]),
      detail.events,
      'Historial del caso'
    )
  );

  const noteOut = feedback();
  const noteText = h('textarea', { rows: '3', maxlength: '2000' });
  const notes = h(
    'section',
    { 'aria-labelledby': 'h-notas' },
    h('h2', { id: 'h-notas', text: 'Notas internas' }),
    detail.notes.length
      ? h('ul', { class: 'cards' }, detail.notes.map((/** @type {any} */ n) => h('li', { class: 'card' }, h('p', { class: 'meta', text: `${fmtDate(n.createdAt)} · ${n.author ? `Cuenta ${shortId(n.author)}` : 'Sistema'}` }), h('p', { class: 'pre', text: n.body }))))
      : h('p', { class: 'empty', text: 'Sin notas.' }),
    ctx.can('case.note')
      ? h(
          'div',
          { class: 'form' },
          field('note-body', 'Añadir nota', noteText, 'Solo hechos relevantes para la revisión.'),
          actionButton('Guardar nota', async () => {
            if (!noteText.value.trim()) return;
            try {
              await post(`/admin/cases/${caseId}/notes`, { body: noteText.value.trim() });
              await done('nota');
            } catch (e) {
              noteOut.fail(ctx, e);
            }
          }),
          noteOut.node
        )
      : null
  );

  mount(root, header, summary, workflow, reports, subject, evidence, actionsList, ctx.can('action.apply') ? applyForm(ctx, c, done, detail.subjectPhotoId) : null, appeals, history, notes);
}

// ---------------------------------------------------------------- evidencia
/**
 * @param {import('../ui.js').Ctx} ctx
 * @param {any} c
 * @param {any} ev
 */
function evidenceCard(ctx, c, ev) {
  if (ev.withheld) {
    return h(
      'li',
      { class: 'card' },
      h('p', { class: 'card-title' }, label.evidence(ev.kind), ' ', badge('Retenido', 'danger')),
      h('p', { class: 'meta', text: `Capturada: ${fmtDate(ev.capturedAt)}` }),
      notice(WITHHELD_TEXT, 'danger')
    );
  }
  const body = h('div', { class: 'evidence-body' });
  const btn = actionButton('Ver evidencia', async () => {
    try {
      const full = await get(`/admin/evidence/${ev.id}`);
      const parts = [renderValue(full.content)];
      if (full.hasPhoto) parts.push(photoBox(ctx, `/admin/evidence/${ev.id}/photo`, c.restricted || ev.sensitive));
      body.replaceChildren(...parts);
      btn.remove();
    } catch (e) {
      body.replaceChildren(errorNode(ctx, e));
    }
  });
  return h(
    'li',
    { class: 'card' },
    h('p', { class: 'card-title' }, label.evidence(ev.kind), ' ', ev.sensitive ? badge('Sensible', 'danger') : null, ev.purged ? [' ', badge('Purgada', 'neutral')] : null),
    h('p', { class: 'meta', text: `Capturada: ${fmtDate(ev.capturedAt)}` }),
    ev.purged ? h('p', { class: 'hint', text: 'El contenido ya no se conserva.' }) : btn,
    body
  );
}

/**
 * Foto bajo demanda: se pide con Authorization, se muestra como blob y se libera al salir.
 * @param {import('../ui.js').Ctx} ctx
 * @param {string} path
 * @param {boolean} sensitive
 * @param {Record<string, string>} [query]
 */
export function photoBox(ctx, path, sensitive, query = { variant: 'thumb' }) {
  const box = h('div', { class: 'photo-box' });
  const show = actionButton('Mostrar foto', async () => {
    if (sensitive) {
      const ok = await confirmDialog({
        title: 'Mostrar foto sensible',
        lines: [h('p', { text: 'La imagen puede ser sensible o pertenecer a un caso restringido. La consulta queda auditada. No la descargues ni la compartas.' })],
        confirmLabel: 'Mostrar foto',
      });
      if (!ok) return;
    }
    try {
      const blob = await request('GET', path, { blob: true, query });
      const img = h('img', { src: blobUrl(blob), alt: 'Foto bajo revisión', class: 'review-photo' });
      const hide = h('button', { type: 'button', class: 'btn', text: 'Ocultar foto', onClick: () => box.replaceChildren(show) });
      box.replaceChildren(img, hide);
    } catch (e) {
      box.replaceChildren(errorNode(ctx, e), show);
    }
  });
  box.appendChild(show);
  return box;
}

// ---------------------------------------------------------------- medidas
/**
 * @param {import('../ui.js').Ctx} ctx
 * @param {any} a
 */
function actionCard(ctx, a) {
  const out = feedback();
  const card = h(
    'li',
    { class: 'card' },
    h('p', { class: 'card-title' }, label.action(a.kind), ' ', badge(label.actionStatus(a.status), a.status === 'active' ? 'warn' : 'neutral'), a.preventive ? [' ', badge('Preventiva', 'info')] : null),
    dl([
      ['Motivo', label.category(a.reasonCode)],
      ['Desde', fmtDate(a.startsAt)],
      ['Hasta', a.endsAt ? fmtDate(a.endsAt) : 'Sin fin'],
      ['Aplicada por', a.appliedBy ? `Cuenta ${shortId(a.appliedBy)}` : '—'],
      ['Objetivo', a.targetPhotoId ? `Foto ${shortId(a.targetPhotoId)}` : a.targetField || null],
      ['Justificación interna', a.justification],
      ['Revocada', a.revokedAt ? `${fmtDate(a.revokedAt)} · ${a.revokeReason || ''}` : null],
    ]),
    out.node
  );
  const revocable = a.status === 'active' && (ctx.can('action.revoke') || ctx.can('action.revoke_own'));
  if (revocable) {
    const reason = h('input', { type: 'text', maxlength: '500', autocomplete: 'off' });
    card.append(
      h(
        'div',
        { class: 'form-row' },
        field(`rev-${a.id}`, 'Motivo de la revocación (obligatorio)', reason),
        actionButton(
          'Revocar medida',
          async () => {
            if (!reason.value.trim()) {
              out.fail(ctx, new ApiError(422, null, 'Indica el motivo de la revocación.'));
              return;
            }
            const ok = await confirmDialog({
              title: 'Revocar medida',
              lines: [h('p', { text: `Se retirará «${label.action(a.kind)}» y la persona recuperará lo que esta medida limitaba.` }), h('p', { text: `Motivo: ${reason.value.trim()}` })],
              confirmLabel: 'Revocar medida',
            });
            if (!ok) return;
            try {
              await post(`/admin/actions/${a.id}/revoke`, { reason: reason.value.trim() });
              ctx.reload();
            } catch (e) {
              out.fail(ctx, e);
            }
          },
          'btn btn-danger'
        )
      )
    );
  }
  return card;
}

/**
 * Formulario de aplicar medida. Nunca se aplica sin el diálogo de confirmación.
 * @param {import('../ui.js').Ctx} ctx
 * @param {any} c
 * @param {(t: string) => Promise<void>} done
 * @param {string | null} subjectPhotoId  foto del caso (solo el id), para retirarla sin verla
 */
function applyForm(ctx, c, done, subjectPhotoId) {
  const out = feedback();
  const kind = select(Object.entries(ACTION_KINDS), 'warning');
  const reason = select(Object.entries(CATEGORIES), c.category);
  const duration = h('input', { type: 'number', min: '1', max: '8760', inputmode: 'numeric' });
  const photoId = h('input', { type: 'text', autocomplete: 'off', value: subjectPhotoId || '' });
  const why = h('textarea', { rows: '3', maxlength: '1000' });
  const fieldSel = select([
    ['', 'Ninguno'],
    ['first_name', 'Nombre'],
    ['bio', 'Biografía'],
    ['occupation', 'Ocupación'],
  ]);
  const preventive = h('input', { type: 'checkbox' });
  const durationField = field('a-duration', 'Duración en horas', duration, 'Obligatoria en suspensión temporal y medidas preventivas; en restricciones, vacío = hasta revocarla (solo supervisión).');
  const targetBox = h('div', { class: 'form-row' }, field('a-photo', 'Foto objetivo (id)', photoId), field('a-field', 'Campo objetivo', fieldSel));
  const sync = () => {
    durationField.hidden = !(TIMED.has(kind.value) || preventive.checked);
    targetBox.hidden = kind.value !== 'content_removal';
  };
  kind.addEventListener('change', sync);
  preventive.addEventListener('change', sync);
  sync();

  const submit = actionButton(
    'Revisar y aplicar…',
    async () => {
      out.clear();
      if (why.value.trim().length < 10) {
        out.fail(ctx, new ApiError(422, null, 'Escribe la justificación interna (al menos 10 caracteres).'));
        return;
      }
      const hours = duration.value ? Number(duration.value) : null;
      const target = kind.value === 'content_removal' ? { photoId: photoId.value.trim() || null, field: fieldSel.value || null } : null;
      const ok = await confirmDialog({
        title: 'Confirmar medida',
        lines: [
          h('p', { text: 'Vas a aplicar una medida sobre la persona denunciada. Es una decisión con efecto real y queda auditada.' }),
          dl([
            ['Medida', label.action(kind.value)],
            ['Motivo', label.category(reason.value)],
            ['Duración', hours ? `${hours} h` : 'Sin fin / no aplica'],
            ['Objetivo', target ? target.photoId || target.field || 'No indicado' : 'La cuenta'],
            ['Preventiva', preventive.checked ? 'Sí' : 'No'],
          ]),
        ],
        confirmLabel: 'Confirmar y aplicar',
        danger: true,
      });
      if (!ok) return;
      try {
        await post(`/admin/cases/${c.id}/actions`, {
          kind: kind.value,
          reasonCode: reason.value,
          durationHours: hours,
          target,
          preventive: preventive.checked,
          justification: why.value.trim(),
          expectedVersion: c.version,
          confirm: true,
        });
        await done('medida');
      } catch (e) {
        out.fail(ctx, e);
      }
    },
    'btn btn-primary'
  );

  return h(
    'section',
    { 'aria-labelledby': 'h-aplicar' },
    h('h2', { id: 'h-aplicar', text: 'Aplicar medida' }),
    h(
      'div',
      { class: 'form' },
      field('a-kind', 'Medida', kind),
      field('a-reason', 'Motivo (categoría)', reason),
      durationField,
      targetBox,
      field('a-why', 'Justificación interna (obligatoria)', why, 'Hechos y norma incumplida, entre 10 y 1000 caracteres. No la ve la persona afectada.'),
      h('div', { class: 'field field-inline' }, (preventive.id = 'a-prev', preventive), h('label', { for: 'a-prev', text: 'Medida preventiva (solo restringir contacto, 1–72 h)' })),
      submit,
      out.node
    )
  );
}
