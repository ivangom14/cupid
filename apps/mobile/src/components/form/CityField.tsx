import { useCallback, useEffect, useRef, useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { spacing } from '@/design';

import { AppText } from '../AppText';
import { Button } from '../Button';
import { OptionRows } from './OptionRows';
import { TextField } from './TextField';

export interface CityOption {
  id: string;
  name: string;
  province: string;
}

export const CITY_SEARCH_DEBOUNCE_MS = 300;
export const CITY_SEARCH_MIN_CHARS = 2;

interface Props {
  label?: string;
  /** Texto visible: el municipio elegido o lo que se está escribiendo. */
  text: string;
  /** Id del municipio elegido (código INE); `null` si solo hay texto sin elegir. */
  selectedId: string | null;
  onChange: (next: { city: string; cityId: string | null }) => void;
  /** Búsqueda por prefijo (el llamador decide de dónde sale: servidor o lista local). */
  search: (query: string) => Promise<readonly CityOption[]>;
  optional?: boolean;
  error?: string | null;
  helper?: string;
  maxLength?: number;
  onBlur?: () => void;
  debounceMs?: number;
  testID?: string;
}

/** Resultado de la búsqueda de `query` (se descarta si el texto ya es otro). */
type Results =
  | { query: string; state: 'error' }
  | { query: string; state: 'done'; options: readonly CityOption[] };

/**
 * Selector de municipio con búsqueda: escribir lanza la búsqueda con *debounce* (no una petición por
 * tecla) y a partir de 2 caracteres; se elige una opción de la lista y se guardan id y nombre. Cada
 * opción es un botón de radio accesible; el campo mantiene la fuente ≥ 16 px (`FieldInput`).
 */
export function CityField({
  label = 'Ciudad',
  text,
  selectedId,
  onChange,
  search,
  optional,
  error,
  helper,
  maxLength,
  onBlur,
  debounceMs = CITY_SEARCH_DEBOUNCE_MS,
  testID = 'field-city',
}: Props) {
  const [results, setResults] = useState<Results | null>(null);
  // Solo se busca tras escribir (no al abrir con un municipio ya elegido).
  const [typed, setTyped] = useState(false);
  const [nonce, setNonce] = useState(0);
  const searchRef = useRef(search);
  useEffect(() => {
    searchRef.current = search;
  });

  const query = text.trim();
  const active = typed && [...query].length >= CITY_SEARCH_MIN_CHARS;
  useEffect(() => {
    if (!active) return;
    let current = true;
    const timer = setTimeout(() => {
      searchRef
        .current(query)
        .then((options) => {
          if (current) setResults({ query, state: 'done', options });
        })
        .catch(() => {
          if (current) setResults({ query, state: 'error' });
        });
    }, debounceMs);
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [query, active, debounceMs, nonce]);

  const retry = useCallback(() => {
    setResults(null);
    setNonce((n) => n + 1);
  }, []);

  // Lo que se pinta: solo resultados del texto actual; mientras no lleguen, «Buscando…».
  const shown = active && results?.query === query ? results : null;
  const loading = active && shown === null;

  const choose = (id: string) => {
    if (shown?.state !== 'done') return;
    const option = shown.options.find((o) => o.id === id);
    if (!option) return;
    setTyped(false);
    setResults(null);
    onChange({ city: option.name, cityId: option.id });
  };

  return (
    <View style={styles.wrap} testID={`${testID}-wrap`}>
      <TextField
        label={label}
        value={text}
        onChangeText={(value) => {
          setTyped(true);
          onChange({ city: value, cityId: null });
        }}
        maxLength={maxLength}
        optional={optional}
        error={error}
        onBlur={onBlur}
        helper={helper}
        autoComplete="off"
        testID={testID}
      />
      {selectedId && !typed ? (
        <AppText variant="caption" tone="muted" testID={`${testID}-selected`}>
          Municipio elegido
        </AppText>
      ) : null}
      {loading ? (
        <AppText
          variant="caption"
          tone="muted"
          accessibilityRole="progressbar"
          accessibilityLiveRegion="polite"
          testID={`${testID}-loading`}
        >
          Buscando…
        </AppText>
      ) : null}
      {shown?.state === 'error' ? (
        <View style={styles.wrap} testID={`${testID}-search-error`}>
          <AppText variant="caption" tone="accent" accessibilityRole="alert">
            No hemos podido buscar municipios.
          </AppText>
          <Button
            label="Reintentar"
            variant="secondary"
            onPress={retry}
            testID={`${testID}-retry`}
          />
        </View>
      ) : null}
      {shown?.state === 'done' && shown.options.length === 0 ? (
        <AppText
          variant="caption"
          tone="muted"
          accessibilityLiveRegion="polite"
          testID={`${testID}-empty`}
        >
          No encontramos ese municipio. Prueba con otro nombre.
        </AppText>
      ) : null}
      {shown?.state === 'done' && shown.options.length > 0 ? (
        <OptionRows
          mode="radio"
          options={shown.options.map((o) => ({
            id: o.id,
            label: o.name,
            description: o.province,
          }))}
          selected={selectedId ? [selectedId] : []}
          onPress={choose}
          accessibilityLabel="Municipios encontrados"
          testIDPrefix={`${testID}-option`}
        />
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({ wrap: { gap: spacing.xs + 2 } });
