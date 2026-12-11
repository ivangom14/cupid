import { act, fireEvent, render, screen } from '@testing-library/react-native';
import { useState } from 'react';

import { CITY_SEARCH_DEBOUNCE_MS, CityField, type CityOption } from './CityField';

const OPTIONS: CityOption[] = [
  { id: '28079', name: 'Madrid', province: 'Madrid' },
  { id: '28092', name: 'Móstoles', province: 'Madrid' },
];

function Harness({
  search,
  onValue,
}: {
  search: (q: string) => Promise<readonly CityOption[]>;
  onValue?: (v: { city: string; cityId: string | null }) => void;
}) {
  const [v, setV] = useState<{ city: string; cityId: string | null }>({ city: '', cityId: null });
  return (
    <CityField
      text={v.city}
      selectedId={v.cityId}
      search={search}
      onChange={(n) => {
        setV(n);
        onValue?.(n);
      }}
    />
  );
}

const type = async (text: string) => fireEvent.changeText(screen.getByTestId('field-city'), text);
const settle = async (ms = CITY_SEARCH_DEBOUNCE_MS) => {
  await act(async () => {
    jest.advanceTimersByTime(ms);
  });
};

beforeEach(() => jest.useFakeTimers());
afterEach(() => jest.useRealTimers());

describe('CityField', () => {
  it('debounces (one request for several keystrokes) and needs 2 characters', async () => {
    const search = jest.fn().mockResolvedValue(OPTIONS);
    await render(<Harness search={search} />);
    await type('M');
    await settle(1000);
    expect(search).not.toHaveBeenCalled();
    await type('Ma');
    await settle(100);
    await type('Mad');
    await settle(100);
    await type('Madr');
    expect(search).not.toHaveBeenCalled();
    expect(screen.getByTestId('field-city-loading')).toBeTruthy();
    await settle();
    expect(search).toHaveBeenCalledTimes(1);
    expect(search).toHaveBeenCalledWith('Madr');
  });

  it('shows options as radios, chooses one and stores id and name', async () => {
    const onValue = jest.fn();
    await render(<Harness search={() => Promise.resolve(OPTIONS)} onValue={onValue} />);
    await type('Ma');
    await settle();
    const option = await screen.findByTestId('field-city-option-28079');
    expect(option.props.accessibilityRole).toBe('radio');
    await fireEvent.press(option);
    expect(onValue).toHaveBeenLastCalledWith({ city: 'Madrid', cityId: '28079' });
    expect(screen.queryByTestId('field-city-option-28092')).toBeNull();
    expect(screen.getByTestId('field-city')).toHaveProp('value', 'Madrid');
  });

  it('editing the chosen city clears the id (a text without a municipality is not valid)', async () => {
    const onValue = jest.fn();
    await render(<Harness search={() => Promise.resolve(OPTIONS)} onValue={onValue} />);
    await type('Ma');
    await settle();
    await fireEvent.press(await screen.findByTestId('field-city-option-28079'));
    await type('Madri');
    expect(onValue).toHaveBeenLastCalledWith({ city: 'Madri', cityId: null });
  });

  it('empty result and error states, with retry', async () => {
    const search = jest.fn().mockResolvedValueOnce([]).mockRejectedValueOnce(new Error('x'));
    await render(<Harness search={search} />);
    await type('Zz');
    await settle();
    expect(await screen.findByTestId('field-city-empty')).toBeTruthy();
    await type('Zzz');
    await settle();
    expect(await screen.findByTestId('field-city-search-error')).toBeTruthy();
    search.mockResolvedValue(OPTIONS);
    await fireEvent.press(screen.getByTestId('field-city-retry'));
    await settle();
    expect(await screen.findByTestId('field-city-option-28079')).toBeTruthy();
  });

  it('ignores a late answer for text that was already replaced', async () => {
    let resolveFirst!: (o: CityOption[]) => void;
    const search = jest
      .fn()
      .mockImplementationOnce(() => new Promise<CityOption[]>((r) => (resolveFirst = r)))
      .mockResolvedValueOnce([{ id: '08019', name: 'Barcelona', province: 'Barcelona' }]);
    await render(<Harness search={search} />);
    await type('Ma');
    await settle();
    await type('Ba');
    await settle();
    expect(await screen.findByTestId('field-city-option-08019')).toBeTruthy();
    await act(async () => resolveFirst(OPTIONS));
    expect(screen.queryByTestId('field-city-option-28079')).toBeNull();
  });
});
