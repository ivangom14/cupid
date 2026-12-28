import { render, screen } from '@testing-library/react-native';
import { StyleSheet } from 'react-native';

import { pairs } from '@/data/mock/fixtures';
import type { CandidatePair } from '@/domain';

import { PairCard, QUIP_CAPTION } from './PairCard';

const demo = pairs[0]!;
const bare: CandidatePair = { ...demo, quip: null };
const photoHeight = (id: string) =>
  StyleSheet.flatten(screen.getByTestId(`photo-frame-${id}`).props.style).height as number;

describe('PairCard: la frase de la pareja', () => {
  it('shows the inline quip with a caption that leaves the decision to the Cupid', async () => {
    await render(<PairCard pair={demo} width={358} />);
    expect(screen.getByTestId('quip-text')).toHaveTextContent(demo.quip!.text);
    expect(screen.getByText(QUIP_CAPTION)).toBeTruthy();
    expect(screen.queryByText(/Chispas|%/)).toBeNull();
    expect(screen.queryByRole('button')).toBeNull();
  });

  it('keeps a placeholder of the same size while loading, so the photos do not jump', async () => {
    const { rerender } = await render(
      <PairCard pair={bare} width={358} availableHeight={600} quip={{ status: 'loading' }} />,
    );
    expect(screen.getByTestId('quip-loading')).toBeTruthy();
    expect(screen.getByLabelText('Preparando una ocurrencia')).toBeTruthy();
    expect(screen.getByText(QUIP_CAPTION)).toBeTruthy();
    const loadingHeight = photoHeight(demo.first.id);
    await rerender(
      <PairCard
        pair={bare}
        width={358}
        availableHeight={600}
        quip={{ status: 'ready', text: 'Lista' }}
      />,
    );
    expect(screen.getByText('Lista')).toBeTruthy();
    expect(screen.queryByTestId('quip-loading')).toBeNull();
    expect(photoHeight(demo.first.id)).toBe(loadingHeight);
  });

  it('shows no section at all when there is no quip and none is coming', async () => {
    await render(<PairCard pair={bare} width={358} />);
    expect(screen.queryByTestId('pair-quip')).toBeNull();
    expect(screen.queryByText(QUIP_CAPTION)).toBeNull();
  });
});
