import { useEffect, useRef, useState } from 'react';
import {
  Platform,
  Pressable,
  StyleSheet,
  View,
  type AccessibilityActionEvent,
  type LayoutChangeEvent,
  type ViewStyle,
} from 'react-native';
import { GestureDetector, usePanGesture, useTapGesture } from 'react-native-gesture-handler';

import { colors, MIN_TOUCH, radii, shadows, spacing } from '@/design';
import { haptic } from '@/lib/haptics';
import { useFocusVisible } from '@/platform';

import { AppText } from '../AppText';
import { focusRing, pressFeedback, type PressState } from '../interaction';
import {
  nearestThumb,
  positionFromValue,
  stepFrom,
  valueFromPosition,
  withThumbValue,
  type SliderScale,
} from './sliderMath';

const THUMB = MIN_TOUCH;
const KNOB = 26;
const RAIL = 6;
const KEY_PAGE_STEPS = 10;
/** Pan horizontal; el vertical queda para el scroll de la página. */
const ACTIVE_OFFSET_X = 6;
const FAIL_OFFSET_Y = 12;

const webTouchAction = Platform.select({ web: { touchAction: 'pan-y' } as ViewStyle });

export interface SliderBaseProps {
  scale: SliderScale;
  /** Uno (deslizador) o dos valores (rango, `values[0] ≤ values[1]`). */
  values: readonly number[];
  onChange: (values: number[]) => void;
  /** Nombre accesible de cada control («Edad mínima»). */
  thumbLabels: readonly string[];
  /** Nombre corto sobre sus botones −/+ (solo en rangos). */
  shortLabels?: readonly string[];
  /** testID de cada control. */
  thumbTestIDs: readonly string[];
  /** Texto accesible del valor («25 años», «50 km»). */
  formatValue: (value: number) => string;
  /** Prefijo de los testID de la pista y de sus gestos. */
  testID: string;
}

interface KeyEventLike {
  key?: string;
  preventDefault?: () => void;
}

function StepperButton({
  symbol,
  label,
  disabled,
  onPress,
  testID,
}: {
  symbol: string;
  label: string;
  disabled: boolean;
  onPress: () => void;
  testID: string;
}) {
  const { focusVisible, focusProps } = useFocusVisible();
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      aria-disabled={disabled}
      disabled={disabled}
      onPress={onPress}
      testID={testID}
      {...focusProps}
      style={(state: PressState) => [
        styles.stepButton,
        disabled && styles.disabled,
        pressFeedback(state, 0.92, focusVisible),
      ]}
    >
      <AppText variant="title" tone="primary">
        {symbol}
      </AppText>
    </Pressable>
  );
}

function Thumb({
  label,
  value,
  scale,
  text,
  left,
  testID,
  onStep,
  onJump,
}: {
  label: string;
  value: number;
  scale: SliderScale;
  text: string;
  left: number;
  testID: string;
  onStep: (direction: 1 | -1, steps?: number) => void;
  onJump: (edge: 'start' | 'end') => void;
}) {
  const { focusVisible, focusProps } = useFocusVisible();
  const onAction = (event: AccessibilityActionEvent) => {
    if (event.nativeEvent.actionName === 'increment') onStep(1);
    if (event.nativeEvent.actionName === 'decrement') onStep(-1);
  };
  const onKeyDown = (event: KeyEventLike) => {
    const handled = (run: () => void) => {
      event.preventDefault?.();
      run();
    };
    switch (event.key) {
      case 'ArrowRight':
      case 'ArrowUp':
        return handled(() => onStep(1));
      case 'ArrowLeft':
      case 'ArrowDown':
        return handled(() => onStep(-1));
      case 'PageUp':
        return handled(() => onStep(1, KEY_PAGE_STEPS));
      case 'PageDown':
        return handled(() => onStep(-1, KEY_PAGE_STEPS));
      case 'Home':
        return handled(() => onJump('start'));
      case 'End':
        return handled(() => onJump('end'));
    }
  };
  return (
    <View
      accessible
      focusable
      accessibilityRole="adjustable"
      accessibilityLabel={label}
      accessibilityValue={{ min: scale.min, max: scale.max, now: value, text }}
      accessibilityActions={[{ name: 'increment' }, { name: 'decrement' }]}
      onAccessibilityAction={onAction}
      testID={testID}
      {...focusProps}
      {...(Platform.OS === 'web' ? ({ onKeyDown } as object) : {})}
      style={[styles.thumb, { left }]}
    >
      <View style={[styles.knob, focusVisible && focusRing]} />
    </View>
  );
}

/**
 * Pista con uno o dos controles. Arrastre con RNGH (`usePanGesture`: eventos de puntero en web, sin
 * el sistema responder), toque en la pista (mueve el control más cercano), teclado y acciones de
 * accesibilidad (`increment`/`decrement`) y botones −/+ para ajustar con precisión.
 */
export function SliderBase({
  scale,
  values,
  onChange,
  thumbLabels,
  shortLabels,
  thumbTestIDs,
  formatValue,
  testID,
}: SliderBaseProps) {
  const [width, setWidth] = useState(0);
  const usable = Math.max(0, width - THUMB);
  const positions = values.map((v) => positionFromValue(v, usable, scale));

  // Los gestos leen siempre el estado más reciente sin recrearse.
  const live = useRef({ values, usable, scale, onChange });
  useEffect(() => {
    live.current = { values, usable, scale, onChange };
  });
  const active = useRef(0);

  const moveTo = (index: number, x: number) => {
    const { values: current, usable: room, scale: s, onChange: emit } = live.current;
    const next = withThumbValue(current, index, valueFromPosition(x - THUMB / 2, room, s));
    if (next[index] !== current[index]) {
      live.current.values = next;
      emit(next);
    }
  };
  const centers = () =>
    live.current.values.map(
      (v) => positionFromValue(v, live.current.usable, live.current.scale) + THUMB / 2,
    );

  const pan = usePanGesture({
    testID: `${testID}-pan`,
    runOnJS: true,
    activeOffsetX: [-ACTIVE_OFFSET_X, ACTIVE_OFFSET_X],
    failOffsetY: [-FAIL_OFFSET_Y, FAIL_OFFSET_Y],
    onActivate: (e) => {
      const start = e.x - e.translationX;
      const current = live.current.values;
      let index = nearestThumb(start, centers());
      // Dos controles juntos: la dirección del arrastre decide cuál se mueve.
      if (current.length === 2 && current[0] === current[1]) index = e.translationX < 0 ? 0 : 1;
      active.current = index;
      moveTo(index, e.x);
    },
    onUpdate: (e) => moveTo(active.current, e.x),
  });
  const tap = useTapGesture({
    testID: `${testID}-tap`,
    runOnJS: true,
    onActivate: (e) => moveTo(nearestThumb(e.x, centers()), e.x),
  });

  const step = (index: number, direction: 1 | -1, steps = 1) => {
    const { values: current, scale: s, onChange: emit } = live.current;
    let value = current[index] ?? s.min;
    for (let i = 0; i < steps; i += 1) value = stepFrom(value, direction, s);
    const next = withThumbValue(current, index, value);
    if (next[index] === current[index]) return;
    haptic('selection');
    live.current.values = next;
    emit(next);
  };
  const jump = (index: number, edge: 'start' | 'end') => {
    const { values: current, scale: s, onChange: emit } = live.current;
    const next = withThumbValue(current, index, edge === 'start' ? s.min : s.max);
    if (next[index] === current[index]) return;
    live.current.values = next;
    emit(next);
  };

  const onLayout = (e: LayoutChangeEvent) => setWidth(e.nativeEvent.layout.width);
  const first = positions[0] ?? 0;
  const last = positions[positions.length - 1] ?? 0;
  const fillLeft = values.length > 1 ? first + THUMB / 2 : THUMB / 2;
  const fillWidth = values.length > 1 ? last - first : first;

  return (
    <View style={styles.wrap}>
      {/* Toque en la pista (mueve el control más cercano) y, dentro, el arrastre con Pan. */}
      <GestureDetector gesture={tap}>
        <View style={[styles.area, webTouchAction]} onLayout={onLayout} testID={`${testID}-track`}>
          <GestureDetector gesture={pan}>
            <View style={styles.area}>
              <View style={styles.rail} />
              <View style={[styles.fill, { left: fillLeft, width: fillWidth }]} />
              {values.map((value, index) => (
                <Thumb
                  key={thumbTestIDs[index] ?? index}
                  label={thumbLabels[index] ?? ''}
                  value={value}
                  scale={scale}
                  text={formatValue(value)}
                  left={positions[index] ?? 0}
                  testID={thumbTestIDs[index] ?? `${testID}-thumb-${index}`}
                  onStep={(direction, steps) => step(index, direction, steps)}
                  onJump={(edge) => jump(index, edge)}
                />
              ))}
            </View>
          </GestureDetector>
        </View>
      </GestureDetector>
      <View style={styles.buttons}>
        {values.map((value, index) => {
          const id = thumbTestIDs[index] ?? `${testID}-thumb-${index}`;
          const name = (thumbLabels[index] ?? '').toLowerCase();
          return (
            <View key={id} style={styles.group}>
              {shortLabels?.[index] ? (
                <AppText variant="caption" tone="muted">
                  {shortLabels[index]}
                </AppText>
              ) : null}
              <StepperButton
                symbol="−"
                label={`Reducir ${name}`}
                disabled={value <= (values[index - 1] ?? scale.min)}
                onPress={() => step(index, -1)}
                testID={`${id}-minus`}
              />
              <StepperButton
                symbol="+"
                label={`Aumentar ${name}`}
                disabled={value >= (values[index + 1] ?? scale.max)}
                onPress={() => step(index, 1)}
                testID={`${id}-plus`}
              />
            </View>
          );
        })}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: spacing.sm },
  area: { height: THUMB, justifyContent: 'center' },
  rail: {
    position: 'absolute',
    left: THUMB / 2,
    right: THUMB / 2,
    height: RAIL,
    borderRadius: radii.pill,
    backgroundColor: colors.primarySoft,
  },
  fill: {
    position: 'absolute',
    height: RAIL,
    borderRadius: radii.pill,
    backgroundColor: colors.primary,
  },
  thumb: {
    position: 'absolute',
    width: THUMB,
    height: THUMB,
    alignItems: 'center',
    justifyContent: 'center',
  },
  knob: {
    width: KNOB,
    height: KNOB,
    borderRadius: radii.pill,
    backgroundColor: colors.surface,
    borderWidth: 3,
    borderColor: colors.primary,
    ...shadows.soft,
  },
  buttons: { flexDirection: 'row', justifyContent: 'space-between', gap: spacing.md },
  group: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  stepButton: {
    width: MIN_TOUCH,
    height: MIN_TOUCH,
    borderRadius: radii.pill,
    backgroundColor: colors.surface,
    borderWidth: 1.5,
    borderColor: colors.border,
    alignItems: 'center',
    justifyContent: 'center',
  },
  disabled: { opacity: 0.4 },
});
