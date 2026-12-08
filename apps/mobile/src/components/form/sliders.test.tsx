import { act, fireEvent, render, screen } from '@testing-library/react-native';
import { useState } from 'react';
import { GestureHandlerRootView } from 'react-native-gesture-handler';
import { fireGestureHandler, getByGestureTestId } from 'react-native-gesture-handler/jest-utils';

import { RangeSlider } from './RangeSlider';
import { Slider } from './Slider';

const layout = { nativeEvent: { layout: { x: 0, y: 0, width: 344, height: 44 } } };
/** Pista de 344 px: el recorrido útil de los controles (44 px) es de 300 px. */
const USABLE = 300;
const THUMB = 44;

function AgeHarness({ initial = [25, 38] as [number, number] }) {
  const [value, setValue] = useState<[number, number]>(initial);
  return (
    <GestureHandlerRootView>
      <RangeSlider
        label="Edad"
        value={value}
        onChange={setValue}
        min={18}
        max={99}
        unit="años"
        thumbLabels={['Edad mínima', 'Edad máxima']}
        shortLabels={['Mínima', 'Máxima']}
        thumbTestIDs={['pref-age-min', 'pref-age-max']}
        testID="pref-age-range"
      />
    </GestureHandlerRootView>
  );
}

function DistanceHarness({ initial = 50 }) {
  const [value, setValue] = useState(initial);
  return (
    <GestureHandlerRootView>
      <Slider
        label="Distancia máxima"
        value={value}
        onChange={setValue}
        min={5}
        max={300}
        step={5}
        unit="km"
        testID="pref-distance"
      />
    </GestureHandlerRootView>
  );
}

const adjust = (testID: string, actionName: 'increment' | 'decrement') =>
  fireEvent(screen.getByTestId(testID), 'accessibilityAction', { nativeEvent: { actionName } });

describe('RangeSlider', () => {
  it('shows «25 – 38 años» and exposes adjustable thumbs with values and actions', async () => {
    await render(<AgeHarness />);
    expect(screen.getByTestId('pref-age-range-value')).toHaveTextContent('25 – 38 años');
    const min = screen.getByTestId('pref-age-min');
    expect(min.props.accessibilityRole).toBe('adjustable');
    expect(min.props.accessibilityLabel).toBe('Edad mínima');
    expect(min.props.accessibilityValue).toEqual({ min: 18, max: 99, now: 25, text: '25 años' });
    expect(min.props.accessibilityActions).toEqual([{ name: 'increment' }, { name: 'decrement' }]);
    expect(screen.getByTestId('pref-age-max').props.accessibilityValue.now).toBe(38);
  });

  it('increment / decrement actions move one step', async () => {
    await render(<AgeHarness />);
    await adjust('pref-age-min', 'increment');
    await adjust('pref-age-max', 'decrement');
    await adjust('pref-age-max', 'decrement');
    expect(screen.getByTestId('pref-age-range-value')).toHaveTextContent('26 – 36 años');
    expect(screen.getByTestId('pref-age-min').props.accessibilityValue.now).toBe(26);
  });

  it('the minimum stops at 18 and the thumbs never cross', async () => {
    await render(<AgeHarness initial={[19, 20]} />);
    await adjust('pref-age-min', 'decrement');
    await adjust('pref-age-min', 'decrement');
    expect(screen.getByTestId('pref-age-range-value')).toHaveTextContent('18 – 20 años');
    expect(screen.getByLabelText('Reducir edad mínima')).toBeDisabled();
    await adjust('pref-age-min', 'increment');
    await adjust('pref-age-min', 'increment');
    await adjust('pref-age-min', 'increment');
    expect(screen.getByTestId('pref-age-range-value')).toHaveTextContent('20 – 20 años');
    expect(screen.getByLabelText('Aumentar edad mínima')).toBeDisabled();
    await adjust('pref-age-max', 'decrement');
    expect(screen.getByTestId('pref-age-range-value')).toHaveTextContent('20 – 20 años');
    expect(screen.getByLabelText('Reducir edad máxima')).toBeDisabled();
    await adjust('pref-age-max', 'increment');
    expect(screen.getByTestId('pref-age-range-value')).toHaveTextContent('20 – 21 años');
  });

  it('the − / + buttons fine-tune each control', async () => {
    await render(<AgeHarness />);
    await fireEvent.press(screen.getByTestId('pref-age-min-plus'));
    await fireEvent.press(screen.getByTestId('pref-age-max-minus'));
    expect(screen.getByTestId('pref-age-range-value')).toHaveTextContent('26 – 37 años');
  });

  it('dragging moves the closest thumb with RNGH Pan and cannot cross the other one', async () => {
    await render(<AgeHarness />);
    await fireEvent(screen.getByTestId('pref-age-range-track'), 'layout', layout);
    const pan = getByGestureTestId('pref-age-range-pan');
    // Posición del control mínimo (25): (25-18)/81 · 300 + 22 ≈ 48 px. Se arrastra hasta el 40 %.
    const start = ((25 - 18) / 81) * USABLE + THUMB / 2;
    const target = 0.4 * USABLE + THUMB / 2; // 18 + 0,4 · 81 ≈ 50
    await act(async () => {
      fireGestureHandler(pan, [
        { x: start + 8, translationX: 8 },
        { x: target, translationX: target - start },
      ]);
    });
    // El mínimo se queda en el máximo (38): no cruza.
    expect(screen.getByTestId('pref-age-range-value')).toHaveTextContent('38 – 38 años');
    // Ahora ambos están en 38: la dirección del arrastre decide cuál se mueve (a la derecha, el máximo).
    const from = ((38 - 18) / 81) * USABLE + THUMB / 2;
    const to = 0.9 * USABLE + THUMB / 2; // 18 + 0,9 · 81 ≈ 91
    await act(async () => {
      fireGestureHandler(pan, [
        { x: from + 8, translationX: 8 },
        { x: to, translationX: to - from },
      ]);
    });
    expect(screen.getByTestId('pref-age-range-value')).toHaveTextContent('38 – 91 años');
  });

  it('tapping the track moves the nearest thumb', async () => {
    await render(<AgeHarness />);
    await fireEvent(screen.getByTestId('pref-age-range-track'), 'layout', layout);
    const tap = getByGestureTestId('pref-age-range-tap');
    // Cerca del control máximo (38 → ≈ 128 px): se pulsa al 80 % (≈ 83).
    const x = 0.8 * USABLE + THUMB / 2;
    await act(async () => {
      fireGestureHandler(tap, [{ x }, { x }]);
    });
    expect(screen.getByTestId('pref-age-min').props.accessibilityValue.now).toBe(25);
    expect(screen.getByTestId('pref-age-max').props.accessibilityValue.now).toBe(83);
    // Cerca del mínimo: se pulsa al 0 %.
    await act(async () => {
      fireGestureHandler(tap, [{ x: THUMB / 2 }, { x: THUMB / 2 }]);
    });
    expect(screen.getByTestId('pref-age-min').props.accessibilityValue.now).toBe(18);
  });
});

describe('Slider (distancia)', () => {
  it('shows «50 km» and steps by 5', async () => {
    await render(<DistanceHarness />);
    expect(screen.getByTestId('pref-distance-value')).toHaveTextContent('50 km');
    const thumb = screen.getByTestId('pref-distance');
    expect(thumb.props.accessibilityRole).toBe('adjustable');
    expect(thumb.props.accessibilityValue).toEqual({ min: 5, max: 300, now: 50, text: '50 km' });
    await adjust('pref-distance', 'increment');
    expect(screen.getByTestId('pref-distance-value')).toHaveTextContent('55 km');
    await fireEvent.press(screen.getByTestId('pref-distance-minus'));
    await fireEvent.press(screen.getByTestId('pref-distance-minus'));
    expect(screen.getByTestId('pref-distance-value')).toHaveTextContent('45 km');
  });

  it('keeps an off-grid value and rounds only when moved', async () => {
    await render(<DistanceHarness initial={52} />);
    expect(screen.getByTestId('pref-distance-value')).toHaveTextContent('52 km');
    await adjust('pref-distance', 'decrement');
    expect(screen.getByTestId('pref-distance-value')).toHaveTextContent('50 km');
  });

  it('clamps to 5 and 300', async () => {
    await render(<DistanceHarness initial={5} />);
    await adjust('pref-distance', 'decrement');
    expect(screen.getByTestId('pref-distance-value')).toHaveTextContent('5 km');
    expect(screen.getByLabelText('Reducir distancia máxima')).toBeDisabled();
  });

  it('dragging and tapping set a value on the 5 km grid', async () => {
    await render(<DistanceHarness />);
    await fireEvent(screen.getByTestId('pref-distance-track'), 'layout', layout);
    const x = 0.5 * USABLE + THUMB / 2;
    await act(async () => {
      fireGestureHandler(getByGestureTestId('pref-distance-tap'), [{ x }, { x }]);
    });
    // 5 + 0,5 · 295 = 152,5 → 155 (rejilla de 5).
    expect(screen.getByTestId('pref-distance-value')).toHaveTextContent('155 km');
    const start = x;
    await act(async () => {
      fireGestureHandler(getByGestureTestId('pref-distance-pan'), [
        { x: start + 8, translationX: 8 },
        { x: USABLE + THUMB / 2, translationX: USABLE + THUMB / 2 - start },
      ]);
    });
    expect(screen.getByTestId('pref-distance-value')).toHaveTextContent('300 km');
  });
});
