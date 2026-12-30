import { StyleSheet, View } from 'react-native';

import { AppText, Button } from '@/components';
import { spacing } from '@/design';
import type { ConsentKind, LegalDocument } from '@/domain/auth';

import { CheckRow } from './CheckRow';
import { ACCEPT_LABEL } from './documents';

interface Props {
  documents: readonly LegalDocument[];
  accepted: ReadonlySet<ConsentKind>;
  onToggle: (kind: ConsentKind, on: boolean) => void;
  /** Si se indica, añade el botón para leer los documentos. */
  onRead?: () => void;
  /** Etiqueta de grupo opcional (p. ej. «Opcional»). */
  caption?: string;
}

/**
 * Una casilla independiente por documento y acceso a leerlos. La versión y la marca de borrador se
 * muestran en la pantalla de los documentos (`/auth/legal`), no en cada casilla.
 */
export function DocumentChecks({ documents, accepted, onToggle, onRead, caption }: Props) {
  if (documents.length === 0) return null;
  return (
    <View style={styles.wrap}>
      {caption ? (
        <AppText variant="label" tone="muted">
          {caption}
        </AppText>
      ) : null}
      {documents.map((d) => (
        <CheckRow
          key={d.kind}
          label={ACCEPT_LABEL[d.kind]}
          checked={accepted.has(d.kind)}
          onChange={(on) => onToggle(d.kind, on)}
          testID={`check-${d.kind}`}
        />
      ))}
      {onRead ? (
        <Button
          label="Leer los documentos"
          variant="ghost"
          onPress={onRead}
          testID="read-documents"
        />
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({ wrap: { gap: spacing.xs } });
