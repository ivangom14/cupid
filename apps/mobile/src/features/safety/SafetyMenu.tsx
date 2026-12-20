import { useQueryClient } from '@tanstack/react-query';
import { useCallback, useEffect, useImperativeHandle, useRef, useState, type Ref } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';

import { AppText, Button, ErrorState, IconButton, LoadingState } from '@/components';
import { OptionRows, TextField } from '@/components/form';
import { colors, MIN_TOUCH, radii, spacing } from '@/design';
import {
  categoriesForTarget,
  REPORT_DESCRIPTION_MAX,
  reportCategoryLabel,
  type ReportCategory,
  type SafetyTarget,
} from '@/domain/safety';
import { newUuid } from '@/lib/uuid';

import {
  applySafetyEffects,
  useBlock,
  useReport,
  useReportCategories,
  useSafetyRepository,
} from './hooks';
import { describeSafetyFailure } from './messages';
import { SafetySheet } from './SafetySheet';

type Intent = 'report' | 'block';

type Stage =
  | { name: 'menu' }
  | { name: 'pick'; intent: Intent }
  | { name: 'block'; target: SafetyTarget }
  | { name: 'reason'; target: SafetyTarget }
  | { name: 'detail'; target: SafetyTarget }
  | { name: 'review'; target: SafetyTarget }
  | { name: 'reported'; target: SafetyTarget; blockedToo: boolean }
  | { name: 'blocked'; target: SafetyTarget };

interface Session {
  targets: SafetyTarget[];
  stage: Stage;
  category: ReportCategory | null;
  description: string;
  reportOp: string;
  blockOp: string;
  error: string | null;
}

export interface ExtraMenuItem {
  label: string;
  onPress: () => void;
  testID?: string;
}

/** Apertura desde fuera (p. ej. mantener pulsado un mensaje): abre el menú sobre estos objetivos. */
export interface SafetyMenuHandle {
  open(targets: SafetyTarget[]): void;
}

interface Props {
  /** Control desde fuera; con `hideTrigger` el menú no pinta su botón «⋯». */
  menuRef?: Ref<SafetyMenuHandle>;
  hideTrigger?: boolean;
  /** Texto de la opción de denunciar (p. ej. «Denunciar este mensaje»). */
  reportLabel?: string;
  /** Una persona, o las dos de una pareja de Cupido (se elige por nombre). */
  targets: SafetyTarget[];
  /** Se llama al CERRAR el flujo, después de retirar el contenido afectado de las pantallas. */
  onFinished?: (result: { blocked: SafetyTarget[]; reported: SafetyTarget[] }) => void;
  /** Avisa de que la hoja se abre o se cierra (p. ej. para pausar atajos de teclado). */
  onOpenChange?: (open: boolean) => void;
  /** Opciones propias de la pantalla (p. ej. «Finalizar conexión»). */
  extraItems?: ExtraMenuItem[];
  disabled?: boolean;
  /** Pareja: «Denunciar a Ana» / «Bloquear a Beto»; texto del botón y de la etiqueta accesible. */
  label?: string;
  testID?: string;
}

const newSession = (targets: SafetyTarget[]): Session => ({
  targets,
  stage: { name: 'menu' },
  category: null,
  description: '',
  reportOp: newUuid(),
  blockOp: newUuid(),
  error: null,
});

/**
 * Menú contextual «⋯» de seguridad (Fase 8): Denunciar y Bloquear a la persona que se está viendo.
 * El botón es pequeño y vive en la cabecera (no ocupa la tarjeta). El flujo es cancelable en cada
 * paso. Las acciones llevan un `operationId` por acción (reintento seguro). El contenido afectado se
 * retira al cerrar. En la demo todo es local y la hoja lleva la marca «Demo».
 */
export function SafetyMenu({
  menuRef,
  hideTrigger,
  reportLabel = 'Denunciar',
  targets,
  onFinished,
  onOpenChange,
  extraItems = [],
  disabled,
  label = 'Más opciones',
  testID = 'safety-menu',
}: Props) {
  const qc = useQueryClient();
  const repo = useSafetyRepository();
  const demo = repo.source === 'mock';
  const [session, setSession] = useState<Session | null>(null);
  const block = useBlock();
  const report = useReport();
  const effects = useRef<{ blocked: SafetyTarget[]; reported: SafetyTarget[] }>({
    blocked: [],
    reported: [],
  });
  const finishedRef = useRef(onFinished);
  useEffect(() => {
    finishedRef.current = onFinished;
  });

  const open = session !== null;
  useEffect(() => {
    onOpenChange?.(open);
  }, [open, onOpenChange]);

  const flush = useCallback(() => {
    const done = effects.current;
    effects.current = { blocked: [], reported: [] };
    for (const t of done.blocked) applySafetyEffects(qc, t, 'block');
    for (const t of done.reported) applySafetyEffects(qc, t, 'report');
    if (done.blocked.length > 0 || done.reported.length > 0) finishedRef.current?.(done);
  }, [qc]);
  // Si la pantalla se desmonta con efectos pendientes, se aplican igualmente.
  useEffect(() => flush, [flush]);

  const close = () => {
    setSession(null);
    block.reset();
    report.reset();
    flush();
  };
  const patch = (next: Partial<Session>) => setSession((s) => (s ? { ...s, ...next } : s));
  const go = (stage: Stage) => patch({ stage, error: null });

  const openMenu = () => {
    if (targets.length === 0) return;
    setSession(newSession(targets));
  };
  useImperativeHandle(menuRef, () => ({
    open: (list) => {
      if (list.length > 0) setSession(newSession(list));
    },
  }));

  const single = session?.targets.length === 1 ? session.targets[0]! : null;
  const choose = (intent: Intent) => {
    if (!session) return;
    if (single)
      go(
        intent === 'block' ? { name: 'block', target: single } : { name: 'reason', target: single },
      );
    else go({ name: 'pick', intent });
  };

  const doBlock = async (reported: SafetyTarget) => {
    if (!session) return;
    // Un mensaje se bloquea por su conversación (el servidor termina el match).
    const target: SafetyTarget = reported.blockAs
      ? { ...reported, ref: reported.blockAs, blockAs: undefined }
      : reported;
    try {
      await block.mutateAsync({ target, operationId: session.blockOp });
      effects.current.blocked.push(target);
      patch({ stage: { name: 'blocked', target }, error: null });
    } catch (error) {
      patch({ error: describeSafetyFailure(error) });
    }
  };

  const doReport = async (target: SafetyTarget) => {
    if (!session?.category) return;
    try {
      await report.mutateAsync({
        target,
        category: session.category,
        description: session.description.trim() || null,
        operationId: session.reportOp,
      });
      effects.current.reported.push(target);
      patch({ stage: { name: 'reported', target, blockedToo: false }, error: null });
    } catch (error) {
      patch({ error: describeSafetyFailure(error) });
    }
  };

  const stage = session?.stage;
  let title = 'Más opciones';
  let body: React.ReactNode = null;
  let footer: React.ReactNode = null;
  const cancel = <Button label="Cancelar" variant="ghost" onPress={close} testID="safety-cancel" />;
  const errorLine = session?.error ? (
    <AppText variant="caption" tone="accent" accessibilityRole="alert" testID="safety-error">
      {session.error}
    </AppText>
  ) : null;

  if (session && stage) {
    switch (stage.name) {
      case 'menu': {
        title = 'Más opciones';
        body = (
          <View style={styles.rows}>
            <MenuRow label={reportLabel} onPress={() => choose('report')} testID="safety-report" />
            <MenuRow
              label="Bloquear"
              onPress={() => choose('block')}
              testID="safety-block"
              danger
            />
            {extraItems.map((item) => (
              <MenuRow
                key={item.label}
                label={item.label}
                onPress={() => {
                  close();
                  item.onPress();
                }}
                testID={item.testID}
              />
            ))}
          </View>
        );
        footer = cancel;
        break;
      }
      case 'pick': {
        const verb = stage.intent === 'block' ? 'Bloquear' : 'Denunciar';
        title = `${verb}: ¿a quién?`;
        body = (
          <View style={styles.rows}>
            <AppText tone="muted">Elige a la persona de la pareja.</AppText>
            {session.targets.map((t, i) => (
              <MenuRow
                key={`${t.ref.side ?? i}`}
                label={`${verb} a ${t.name}`}
                onPress={() =>
                  go(
                    stage.intent === 'block'
                      ? { name: 'block', target: t }
                      : { name: 'reason', target: t },
                  )
                }
                testID={`safety-pick-${t.ref.side ?? i}`}
                danger={stage.intent === 'block'}
              />
            ))}
          </View>
        );
        footer = <Button label="Atrás" variant="ghost" onPress={() => go({ name: 'menu' })} />;
        break;
      }
      case 'block': {
        const t = stage.target;
        const pair = t.ref.kind === 'assignment_member';
        title = `¿Bloquear a ${t.name}?`;
        body = (
          <View style={styles.rows} testID="block-effects">
            <Effect text="No podréis ser propuestos el uno al otro ni conectar." />
            <Effect text="Si teníais una conexión, termina." />
            <Effect text="No le avisaremos." />
            {pair ? <Effect text="Saldrás de esta pareja sin que cuente como voto." /> : null}
            <Effect text="Puedes desbloquear cuando quieras en el Centro de seguridad. Desbloquear no restaura nada de lo anterior." />
            {errorLine}
          </View>
        );
        footer = (
          <>
            <Button
              label="Bloquear"
              variant="danger"
              size="lg"
              loading={block.isPending}
              onPress={() => void doBlock(t)}
              testID="block-confirm"
            />
            <Button
              label="Cancelar"
              variant="ghost"
              disabled={block.isPending}
              onPress={close}
              testID="safety-cancel"
            />
          </>
        );
        break;
      }
      case 'reason': {
        const t = stage.target;
        title = `Denunciar a ${t.name}`;
        body = (
          <ReasonStep target={t} session={session} onChange={(category) => patch({ category })} />
        );
        footer = (
          <>
            <Button
              label="Continuar"
              size="lg"
              disabled={!session.category}
              onPress={() => go({ name: 'detail', target: t })}
              testID="report-next"
            />
            {cancel}
          </>
        );
        break;
      }
      case 'detail': {
        const t = stage.target;
        title = 'Cuéntanos más';
        body = (
          <View style={styles.rows}>
            <TextField
              label="Detalles"
              optional
              multiline
              maxLength={REPORT_DESCRIPTION_MAX}
              value={session.description}
              onChangeText={(description) => patch({ description })}
              helper="Escribe solo lo necesario. No incluyas datos que no quieras compartir."
              testID="report-description"
            />
          </View>
        );
        footer = (
          <>
            <Button
              label="Revisar"
              size="lg"
              onPress={() => go({ name: 'review', target: t })}
              testID="report-review"
            />
            <Button
              label="Atrás"
              variant="ghost"
              onPress={() => go({ name: 'reason', target: t })}
            />
          </>
        );
        break;
      }
      case 'review': {
        const t = stage.target;
        title = 'Revisa tu denuncia';
        body = (
          <View style={styles.rows} testID="report-summary">
            <SummaryLine label="Persona" value={t.name} />
            <SummaryLine
              label="Motivo"
              value={session.category ? reportCategoryLabel(session.category) : ''}
            />
            <SummaryLine label="Detalles" value={session.description.trim() || 'Sin detalles'} />
            <AppText variant="caption" tone="muted">
              Una persona del equipo la revisará. No se lo diremos a {t.name}.
            </AppText>
            {errorLine}
          </View>
        );
        footer = (
          <>
            <Button
              label="Enviar denuncia"
              size="lg"
              loading={report.isPending}
              onPress={() => void doReport(t)}
              testID="report-send"
            />
            <Button
              label="Atrás"
              variant="ghost"
              disabled={report.isPending}
              onPress={() => go({ name: 'detail', target: t })}
            />
          </>
        );
        break;
      }
      case 'reported': {
        const t = stage.target;
        const pair = t.ref.kind === 'assignment_member';
        title = 'Hemos recibido tu denuncia';
        body = (
          <View style={styles.rows} testID="report-done">
            <AppText>
              Gracias por avisarnos. La revisaremos. Esto no es una acusación: no cuenta como voto
              ni cambia nada para {t.name} por sí solo.
            </AppText>
            {pair ? (
              <AppText variant="caption" tone="muted">
                Has salido de esta pareja sin votar.
              </AppText>
            ) : null}
            <AppText variant="caption" tone="muted">
              Si estás en peligro inmediato, llama al 112.
            </AppText>
            <AppText variant="bodyStrong">¿Quieres bloquear a {t.name}?</AppText>
            <AppText variant="caption" tone="muted">
              Es opcional. No podréis ser propuestos ni conectar y no le avisaremos.
            </AppText>
            {errorLine}
          </View>
        );
        footer = (
          <>
            <Button label="Listo" size="lg" onPress={close} testID="report-finish" />
            <Button
              label={`Bloquear a ${t.name}`}
              variant="secondary"
              loading={block.isPending}
              onPress={() => void doBlock(t)}
              testID="report-then-block"
            />
          </>
        );
        break;
      }
      case 'blocked': {
        const t = stage.target;
        title = `Has bloqueado a ${t.name}`;
        body = (
          <View style={styles.rows} testID="block-done">
            <AppText>
              No os proponemos el uno al otro y no podéis conectar. No le hemos avisado.
            </AppText>
            <AppText variant="caption" tone="muted">
              Puedes desbloquear cuando quieras en el Centro de seguridad (Perfil).
            </AppText>
          </View>
        );
        footer = <Button label="Listo" size="lg" onPress={close} testID="block-finish" />;
        break;
      }
    }
  }

  return (
    <>
      {hideTrigger ? null : (
        <IconButton
          icon="ellipsis-horizontal"
          label={label}
          size="sm"
          disabled={disabled || targets.length === 0}
          onPress={openMenu}
          testID={testID}
        />
      )}
      <SafetySheet
        visible={open}
        title={title}
        onClose={close}
        footer={footer}
        demo={demo}
        testID="safety-sheet"
      >
        {demo ? (
          <AppText variant="caption" tone="muted" testID="safety-demo-note">
            Demostración: esta acción solo se guarda en este dispositivo y no afecta a ninguna
            cuenta real.
          </AppText>
        ) : null}
        {body}
      </SafetySheet>
    </>
  );
}

function ReasonStep({
  target,
  session,
  onChange,
}: {
  target: SafetyTarget;
  session: Session;
  onChange: (category: ReportCategory) => void;
}) {
  const categories = useReportCategories();
  if (categories.isPending) return <LoadingState label="Cargando motivos…" />;
  if (categories.isError || !categories.data) {
    return (
      <ErrorState
        message="No hemos podido cargar los motivos."
        onRetry={() => void categories.refetch()}
      />
    );
  }
  const ids = categoriesForTarget(categories.data, target.ref.kind);
  return (
    <View style={styles.rows}>
      <AppText tone="muted">¿Qué ocurre con {target.name}?</AppText>
      <OptionRows
        mode="radio"
        accessibilityLabel="Motivo de la denuncia"
        options={ids.map((id) => ({ id, label: reportCategoryLabel(id) }))}
        selected={session.category ? [session.category] : []}
        onPress={(id) => onChange(id as ReportCategory)}
        testIDPrefix="report-reason"
      />
    </View>
  );
}

function MenuRow({
  label,
  onPress,
  danger,
  testID,
}: {
  label: string;
  onPress: () => void;
  danger?: boolean;
  testID?: string;
}) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      onPress={onPress}
      style={({ pressed }) => [styles.menuRow, pressed && styles.menuRowPressed]}
      testID={testID}
    >
      <AppText variant="body" tone={danger ? 'accent' : 'default'}>
        {label}
      </AppText>
    </Pressable>
  );
}

function Effect({ text }: { text: string }) {
  return (
    <View style={styles.effect}>
      <View style={styles.dot} />
      <AppText style={styles.flex}>{text}</AppText>
    </View>
  );
}

function SummaryLine({ label, value }: { label: string; value: string }) {
  return (
    <View style={styles.summary}>
      <AppText variant="caption" tone="muted">
        {label}
      </AppText>
      <AppText variant="bodyStrong">{value}</AppText>
    </View>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  rows: { gap: spacing.sm },
  menuRow: {
    minHeight: MIN_TOUCH,
    justifyContent: 'center',
    paddingHorizontal: spacing.sm,
    borderRadius: radii.sm,
  },
  menuRowPressed: { backgroundColor: colors.primarySoft },
  effect: { flexDirection: 'row', gap: spacing.sm, alignItems: 'flex-start' },
  dot: {
    width: spacing.xs,
    height: spacing.xs,
    marginTop: spacing.sm,
    borderRadius: radii.pill,
    backgroundColor: colors.primary,
  },
  summary: { gap: spacing.xxs },
});
