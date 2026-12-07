import { screen } from '@testing-library/react-native';

import { pairs } from '@/data/mock/fixtures';
import { renderWithProviders } from '@/test/utils';

import { FLECHAZO_REDUCED_MS, FLECHAZO_TOTAL_MS, FlechazoMoment } from './FlechazoMoment';

let mockReduced = false;
jest.mock('@/lib/motion', () => ({
  useReducedMotion: () => mockReduced,
  useDuration: (ms: number) => (mockReduced ? 0 : ms),
  PRESS_SCALE: 0.96,
}));

const moment = { id: 1, pair: pairs[0]!, fromX: 0 };
const show = () =>
  renderWithProviders(
    <FlechazoMoment moment={moment} cardWidth={340} cardHeight={500} onDone={() => undefined} />,
  );

describe('FlechazoMoment', () => {
  afterEach(() => {
    mockReduced = false;
  });

  it('is quick (≈0.6–0.75 s), inert and hidden from assistive tech', async () => {
    expect(FLECHAZO_TOTAL_MS).toBeGreaterThanOrEqual(600);
    expect(FLECHAZO_TOTAL_MS).toBeLessThanOrEqual(750);
    await show();
    const el = screen.getByTestId('flechazo-moment', { includeHiddenElements: true });
    expect(el.props.pointerEvents).toBe('none');
    expect(el.props.accessibilityElementsHidden).toBe(true);
  });

  it('with motion: the arrow crosses the photos and there is a spark', async () => {
    await show();
    expect(screen.getByTestId('flechazo-arrow', { includeHiddenElements: true })).toBeTruthy();
    expect(screen.getByTestId('flechazo-spark', { includeHiddenElements: true })).toBeTruthy();
  });

  it('reduced motion: no arrow or spark travelling, only a short fade of the symbol', async () => {
    mockReduced = true;
    expect(FLECHAZO_REDUCED_MS).toBeLessThan(FLECHAZO_TOTAL_MS);
    await show();
    const el = screen.getByTestId('flechazo-moment', { includeHiddenElements: true });
    expect(screen.queryByTestId('flechazo-arrow', { includeHiddenElements: true })).toBeNull();
    expect(screen.queryByTestId('flechazo-spark', { includeHiddenElements: true })).toBeNull();
    // Sin desplazamiento: ninguna transformación en la instantánea.
    expect(JSON.stringify(el.props.style)).not.toMatch(/translateX/);
  });

  it('renders nothing without a moment', async () => {
    await renderWithProviders(
      <FlechazoMoment moment={null} cardWidth={340} onDone={() => undefined} />,
    );
    expect(screen.queryByTestId('flechazo-moment', { includeHiddenElements: true })).toBeNull();
  });
});
