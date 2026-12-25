import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { StyleSheet, View } from 'react-native';

import {
  AppText,
  Button,
  ErrorState,
  LoadingState,
  OptionRows,
  SelectField,
  ToggleRow,
} from '@/components';
import { spacing } from '@/design';
import {
  CATEGORY_TEXT,
  HALF_HOURS,
  NotificationsError,
  PUSH_MODE_TEXT,
  type CategoryPreference,
  type NotificationPreferences,
  type NotificationPreferencesIn,
  type PushMode,
  type QuietHoursView,
} from '@/domain/notifications';

import { DevicePushSection } from './DevicePushSection';
import { PREFERENCES_KEY, useNotificationsRepository, usePreferences } from './hooks';
import { NotificationsAccountsOnly, NotificationsPage } from './NotificationsPage';

export const CONFLICT_MESSAGE =
  'Tus preferencias cambiaron en otro dispositivo. Las hemos recargado; repite el cambio si hace falta.';

const MODES: PushMode[] = ['generic', 'detailed', 'off'];
const PAUSES = [1, 8, 24] as const;

const deviceZone = () => Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC';

const clock = (iso: string) => {
  const d = new Date(iso);
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
};

type Change = Omit<NotificationPreferencesIn, 'expectedVersion'>;

function usePreferenceChanges() {
  const repo = useNotificationsRepository();
  const qc = useQueryClient();
  const [notice, setNotice] = useState<string | null>(null);
  const store = (next: NotificationPreferences) => qc.setQueryData(PREFERENCES_KEY, next);
  const failed = (error: unknown) => {
    if (error instanceof NotificationsError && error.code === 'version_conflict') {
      setNotice(CONFLICT_MESSAGE);
      void qc.invalidateQueries({ queryKey: PREFERENCES_KEY });
    } else setNotice('No hemos podido guardar el cambio. Inténtalo de nuevo.');
  };
  const update = useMutation({
    mutationFn: (change: Change) => {
      const current = qc.getQueryData<NotificationPreferences>(PREFERENCES_KEY);
      if (!repo || !current) return Promise.reject(new Error('No preferences.'));
      return repo.updatePreferences({ ...change, expectedVersion: current.version });
    },
    onMutate: () => setNotice(null),
    onSuccess: store,
    onError: failed,
  });
  const pause = useMutation({
    mutationFn: (hours: 0 | 1 | 8 | 24) =>
      repo ? repo.pause(hours) : Promise.reject(new Error('No preferences.')),
    onMutate: () => setNotice(null),
    onSuccess: store,
    onError: failed,
  });
  return {
    notice,
    busy: update.isPending || pause.isPending,
    save: (change: Change) => update.mutate(change),
    pause: (hours: 0 | 1 | 8 | 24) => pause.mutate(hours),
  };
}

function Category({
  item,
  pushOff,
  busy,
  onSave,
}: {
  item: CategoryPreference;
  pushOff: boolean;
  busy: boolean;
  onSave: (change: Change) => void;
}) {
  const text = CATEGORY_TEXT[item.category];
  return (
    <View style={styles.category}>
      <ToggleRow
        title={text.title}
        description={text.description}
        value={item.push && !pushOff}
        disabled={busy || pushOff || item.pushConfigurable === false}
        onValueChange={(push) => onSave({ categories: [{ category: item.category, push }] })}
        testID={`pref-push-${item.category}`}
      />
      {item.inAppConfigurable ? (
        <ToggleRow
          title={`En el centro: ${text.title.toLowerCase()}`}
          value={item.inApp}
          disabled={busy}
          onValueChange={(inApp) => onSave({ categories: [{ category: item.category, inApp }] })}
          testID={`pref-inapp-${item.category}`}
        />
      ) : null}
      {item.category === 'account' ? (
        <AppText variant="caption" tone="muted" testID="pref-account-note">
          Los avisos en el centro y los correos de seguridad no se pueden desactivar.
        </AppText>
      ) : null}
    </View>
  );
}

function QuietHours({
  value,
  busy,
  onSave,
}: {
  value: QuietHoursView;
  busy: boolean;
  onSave: (change: Change) => void;
}) {
  const zone = deviceZone();
  const save = (next: Partial<QuietHoursView>) =>
    onSave({ quietHours: { ...value, ...next, timeZone: zone } });
  const options = (current: string) =>
    [...new Set([...HALF_HOURS, current])].sort().map((t) => ({ value: t, label: t }));
  return (
    <View style={styles.section}>
      <ToggleRow
        title="Horario de silencio"
        description="Sin avisos push en las horas que elijas."
        value={value.enabled}
        disabled={busy}
        onValueChange={(enabled) => save({ enabled })}
        testID="pref-quiet"
      />
      {value.enabled ? (
        <>
          <View style={styles.times}>
            {(['start', 'end'] as const).map((edge) => (
              <View key={edge} style={styles.flex}>
                <SelectField
                  label={edge === 'start' ? 'Empieza' : 'Termina'}
                  value={value[edge]}
                  options={options(value[edge])}
                  placeholder="Hora"
                  onChange={(time) => save({ [edge]: time })}
                  testID={`pref-quiet-${edge}`}
                />
              </View>
            ))}
          </View>
          <AppText variant="caption" tone="muted" testID="pref-quiet-zone">
            Zona horaria de este dispositivo: {zone}. Los avisos de seguridad siguen llegando.
          </AppText>
        </>
      ) : null}
    </View>
  );
}

function Pause({
  until,
  busy,
  onPause,
}: {
  until: string | null;
  busy: boolean;
  onPause: (hours: 0 | 1 | 8 | 24) => void;
}) {
  // La pausa caduca sola: se vuelve a mirar el reloj cada minuto.
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 60_000);
    return () => clearInterval(timer);
  }, []);
  const active = until !== null && Date.parse(until) > now;
  return (
    <View style={styles.section}>
      <AppText variant="h2" accessibilityRole="header">
        Pausar
      </AppText>
      {active ? (
        <>
          <AppText variant="bodyStrong" testID="pref-paused">
            Push en pausa hasta las {clock(until)}.
          </AppText>
          <Button
            label="Reanudar"
            variant="secondary"
            disabled={busy}
            onPress={() => onPause(0)}
            testID="pref-resume"
          />
        </>
      ) : (
        <AppText tone="muted">
          Silencia los avisos push un rato. La seguridad sigue llegando.
        </AppText>
      )}
      <View style={styles.pauses}>
        {PAUSES.map((hours) => (
          <Button
            key={hours}
            label={`${hours} h`}
            accessibilityLabel={`Pausar ${hours} ${hours === 1 ? 'hora' : 'horas'}`}
            variant="soft"
            disabled={busy}
            onPress={() => onPause(hours)}
            style={styles.flex}
            testID={`pref-pause-${hours}`}
          />
        ))}
      </View>
    </View>
  );
}

function Preferences({ data }: { data: NotificationPreferences }) {
  const { notice, busy, save, pause } = usePreferenceChanges();
  return (
    <>
      <DevicePushSection />
      {notice ? (
        <AppText variant="bodyStrong" accessibilityRole="alert" testID="pref-notice">
          {notice}
        </AppText>
      ) : null}
      <View style={styles.section}>
        <AppText variant="h2" accessibilityRole="header">
          Contenido de las notificaciones
        </AppText>
        <OptionRows
          mode="radio"
          accessibilityLabel="Contenido de las notificaciones"
          options={MODES.map((id) => ({
            id,
            label: PUSH_MODE_TEXT[id].title,
            description: PUSH_MODE_TEXT[id].description,
          }))}
          selected={[data.pushMode]}
          onPress={(id) => {
            if (!busy && id !== data.pushMode) save({ pushMode: id as PushMode });
          }}
          testIDPrefix="pref-mode"
        />
      </View>
      <View style={styles.section}>
        <AppText variant="h2" accessibilityRole="header">
          Qué quieres recibir
        </AppText>
        <AppText variant="caption" tone="muted">
          El interruptor de cada tema controla sus avisos push.
        </AppText>
        {data.categories.map((item) => (
          <Category
            key={item.category}
            item={item}
            pushOff={data.pushMode === 'off'}
            busy={busy}
            onSave={save}
          />
        ))}
      </View>
      <QuietHours value={data.quietHours} busy={busy} onSave={save} />
      <Pause until={data.pausedUntil} busy={busy} onPause={pause} />
    </>
  );
}

/** `/notifications/settings`: preferencias (se guardan al cambiar). */
export function SettingsScreen() {
  const repo = useNotificationsRepository();
  const query = usePreferences();
  let body;
  if (!repo) body = <NotificationsAccountsOnly />;
  else if (query.isPending) body = <LoadingState label="Cargando tus preferencias…" />;
  else if (!query.data) {
    body = (
      <ErrorState
        message="No hemos podido cargar tus preferencias."
        onRetry={() => void query.refetch()}
      />
    );
  } else body = <Preferences data={query.data} />;
  return (
    <NotificationsPage
      title="Preferencias"
      testID="notification-settings-screen"
      fallback="/notifications"
    >
      {body}
    </NotificationsPage>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  section: { gap: spacing.sm },
  category: { gap: spacing.xs },
  times: { flexDirection: 'row', gap: spacing.md },
  pauses: { flexDirection: 'row', gap: spacing.sm },
});
