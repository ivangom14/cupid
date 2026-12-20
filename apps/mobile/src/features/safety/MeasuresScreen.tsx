import { useRef, useState } from 'react';
import { StyleSheet, View } from 'react-native';

import type { MeasureOut, PhotoNoticeOut } from '@/contracts/api.generated';
import { AppText, Button, Card, Chip, EmptyState, ErrorState, LoadingState } from '@/components';
import { TextField } from '@/components/form';
import { colors, spacing } from '@/design';
import { connectedSince } from '@/features/connections/ConnectionsScreen';
import {
  APPEAL_STATEMENT_MAX,
  APPEAL_STATUS_LABELS,
  appealOutcomeText,
  fieldLabel,
  MEASURE_KIND_LABELS,
  MEASURE_STATUS_LABELS,
  reportCategoryLabel,
} from '@/domain/safety';
import { newUuid } from '@/lib/uuid';

import { useAppeal, useMeasures } from './hooks';
import { describeSafetyFailure } from './messages';
import { SafetyPage } from './SafetyPage';

const PHOTO_STATE_LABELS: Record<PhotoNoticeOut['state'], string> = {
  rejected: 'rechazada',
  restricted: 'restringida',
  removed: 'retirada',
  needs_review: 'en revisión',
};

/** Mis medidas y apelaciones (`/safety/measures`); accesible también con la cuenta suspendida. */
export function MeasuresScreen() {
  const query = useMeasures();
  const appeal = useAppeal();
  const [form, setForm] = useState<{ measureId: string; statement: string } | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const [sent, setSent] = useState(false);
  // Un `operationId` por apelación: se repite en los reintentos tras un fallo.
  const operation = useRef<string | null>(null);

  const submit = () => {
    if (!form) return;
    operation.current ??= newUuid();
    setFailure(null);
    appeal.mutate(
      {
        measureId: form.measureId,
        statement: form.statement.trim() || null,
        operationId: operation.current,
      },
      {
        onSuccess: () => {
          operation.current = null;
          setForm(null);
          setSent(true);
        },
        onError: (error) => setFailure(describeSafetyFailure(error)),
      },
    );
  };
  const cancel = () => {
    operation.current = null;
    setForm(null);
    setFailure(null);
  };

  const data = query.data;
  const empty =
    data !== undefined &&
    data.items.length === 0 &&
    data.removedFields.length === 0 &&
    data.hiddenPhotos.length === 0;

  let body;
  if (query.isPending) body = <LoadingState label="Cargando…" />;
  else if (query.isError || !data) {
    body = (
      <ErrorState
        message="No hemos podido cargar tus medidas."
        onRetry={() => void query.refetch()}
      />
    );
  } else if (empty) {
    body = (
      <EmptyState
        title="No tienes medidas activas"
        message="Si en algún momento limitamos algo en tu cuenta, lo verás aquí y podrás apelar."
      />
    );
  } else {
    body = (
      <View style={styles.root} testID="measures-list">
        {sent ? (
          <Card style={styles.card} accessibilityRole="alert" testID="appeal-sent">
            <AppText variant="bodyStrong">Hemos recibido tu apelación</AppText>
            <AppText variant="caption" tone="muted">
              Una persona la revisará. Mientras tanto, la medida sigue activa.
            </AppText>
          </Card>
        ) : null}
        {data.items.map((m) => (
          <MeasureCard
            key={m.id}
            measure={m}
            editing={form?.measureId === m.id}
            onAppeal={() => {
              setSent(false);
              operation.current = null;
              setForm({ measureId: m.id, statement: '' });
            }}
            statement={form?.measureId === m.id ? form.statement : ''}
            onChange={(statement) => setForm((f) => (f ? { ...f, statement } : f))}
            error={form?.measureId === m.id ? failure : null}
          />
        ))}
        {data.removedFields.length > 0 ? (
          <View style={styles.section} testID="removed-fields">
            <AppText variant="h2" accessibilityRole="header">
              Textos retirados de tu perfil
            </AppText>
            {data.removedFields.map((f) => (
              <AppText key={`${f.field}:${f.createdAt}`} tone="muted">
                {fieldLabel(f.field)} · {connectedSince(f.createdAt)}. Puedes escribirlo de nuevo
                respetando las normas.
              </AppText>
            ))}
          </View>
        ) : null}
        {data.hiddenPhotos.length > 0 ? (
          <View style={styles.section} testID="hidden-photos">
            <AppText variant="h2" accessibilityRole="header">
              Fotos no visibles
            </AppText>
            <AppText tone="muted">
              Estas fotos tuyas no se muestran a otras personas ahora mismo. Puedes cambiarlas o
              eliminarlas desde tu perfil.
            </AppText>
            {data.hiddenPhotos.map((p, i) => (
              <AppText key={p.photoId} variant="caption" tone="subtle">
                Foto {i + 1}: {PHOTO_STATE_LABELS[p.state]}
              </AppText>
            ))}
          </View>
        ) : null}
      </View>
    );
  }

  const footer = form ? (
    <>
      <Button
        label="Enviar apelación"
        size="lg"
        loading={appeal.isPending}
        onPress={submit}
        testID="appeal-send"
      />
      <Button
        label="Cancelar"
        variant="ghost"
        disabled={appeal.isPending}
        onPress={cancel}
        testID="appeal-cancel"
      />
    </>
  ) : undefined;

  return (
    <SafetyPage title="Mis medidas" footer={footer} testID="measures-screen">
      {body}
      {data && data.items.length > 0 && !form ? (
        <AppText variant="caption" tone="muted">
          Apelar no pausa la medida mientras se revisa. Si crees que es un error, cuéntanos por qué.
        </AppText>
      ) : null}
      {form ? null : (
        <AppText variant="caption" tone="subtle">
          Nunca te diremos quién ha podido denunciarte.
        </AppText>
      )}
    </SafetyPage>
  );
}

function MeasureCard({
  measure: m,
  editing,
  statement,
  onChange,
  onAppeal,
  error,
}: {
  measure: MeasureOut;
  editing: boolean;
  statement: string;
  onChange: (value: string) => void;
  onAppeal: () => void;
  error: string | null;
}) {
  const ends = m.endsAt ? ` hasta el ${connectedSince(m.endsAt)}` : '';
  return (
    <Card style={styles.card} testID={`measure-${m.id}`}>
      <View style={styles.head}>
        <AppText variant="title" style={styles.flex}>
          {MEASURE_KIND_LABELS[m.kind]}
        </AppText>
        <Chip
          label={MEASURE_STATUS_LABELS[m.status]}
          tone={m.status === 'active' ? 'accent' : 'neutral'}
          size="sm"
        />
      </View>
      <AppText variant="caption" tone="muted">
        Motivo: {reportCategoryLabel(m.reason)}
      </AppText>
      <AppText variant="caption" tone="muted">
        Desde el {connectedSince(m.startsAt)}
        {ends}
      </AppText>
      {m.notice ? <AppText>{m.notice}</AppText> : null}
      {m.appeal ? (
        <View style={styles.appeal} testID={`appeal-${m.appeal.id}`}>
          <AppText variant="label">Apelación: {APPEAL_STATUS_LABELS[m.appeal.status]}</AppText>
          <AppText variant="caption" tone="muted">
            {appealOutcomeText(m.appeal)}
          </AppText>
        </View>
      ) : editing ? (
        <View style={styles.form}>
          <TextField
            label="¿Por qué crees que es un error?"
            optional
            multiline
            maxLength={APPEAL_STATEMENT_MAX}
            value={statement}
            onChangeText={onChange}
            error={error}
            testID="appeal-statement"
          />
        </View>
      ) : m.appealable ? (
        <Button
          label="Apelar"
          variant="soft"
          onPress={onAppeal}
          accessibilityLabel={`Apelar: ${MEASURE_KIND_LABELS[m.kind]}`}
          testID={`appeal-${m.id}-open`}
        />
      ) : null}
    </Card>
  );
}

const styles = StyleSheet.create({
  root: { gap: spacing.lg },
  flex: { flex: 1 },
  card: { gap: spacing.sm },
  head: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  section: { gap: spacing.sm },
  appeal: {
    gap: spacing.xxs,
    paddingTop: spacing.sm,
    borderTopWidth: 1,
    borderTopColor: colors.border,
  },
  form: { gap: spacing.sm },
});
