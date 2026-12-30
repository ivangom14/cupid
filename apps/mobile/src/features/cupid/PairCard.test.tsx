import { render, screen } from '@testing-library/react-native';
import { StyleSheet } from 'react-native';

import { pairs } from '@/data/mock/fixtures';
import type { CandidatePair } from '@/domain';

import { PairCard } from './PairCard';

const demo = pairs[0]!;
const bare: CandidatePair = { ...demo, quip: null };
const photoHeight = (id: string) =>
  StyleSheet.flatten(screen.getByTestId(`photo-frame-${id}`).props.style).height as number;

describe('PairCard: la frase de la pareja', () => {
  it('shows the inline quip alone, without a fixed caption', async () => {
    await render(<PairCard pair={demo} width={358} />);
    expect(screen.getByTestId('quip-text')).toHaveTextContent(demo.quip!.text);
    expect(screen.queryByTestId('quip-caption')).toBeNull();
    expect(screen.queryByText(/decides tú/)).toBeNull();
    expect(screen.queryByText(/Chispas|%/)).toBeNull();
    expect(screen.queryByRole('button')).toBeNull();
  });

  it('keeps a placeholder of the same size while loading, so the photos do not jump', async () => {
    const { rerender } = await render(
      <PairCard pair={bare} width={358} availableHeight={600} quip={{ status: 'loading' }} />,
    );
    expect(screen.getByTestId('quip-loading')).toBeTruthy();
    expect(screen.getByLabelText('Preparando una ocurrencia')).toBeTruthy();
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
  });
});
