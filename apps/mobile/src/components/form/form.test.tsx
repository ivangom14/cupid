import { fireEvent, render, screen } from '@testing-library/react-native';
import { useState } from 'react';

import {
  ChoiceChips,
  DateOfBirthField,
  FormSection,
  NumberStepper,
  StepProgress,
  TextField,
  toggleChoice,
} from '.';

const OPTIONS = [
  { id: 'a', label: 'A', group: 'g' },
  { id: 'b', label: 'B', group: 'g' },
  { id: 'c', label: 'C' },
];

describe('toggleChoice', () => {
  const base = { mode: 'multiple' as const, options: OPTIONS };
  it('respects max', () => {
    expect(toggleChoice(['a', 'c'], OPTIONS[1]!, { ...base, max: 2 })).toEqual({
      next: ['a', 'c'],
      limitReached: true,
    });
    expect(toggleChoice(['a', 'c'], OPTIONS[0]!, { ...base, max: 2 }).next).toEqual(['c']);
  });
  it('replaces within an exclusive group', () => {
    expect(toggleChoice(['a'], OPTIONS[1]!, { ...base, exclusiveGroups: ['g'] }).next).toEqual([
      'b',
    ]);
  });
  it('single mode picks one', () => {
    expect(toggleChoice(['a'], OPTIONS[2]!, { ...base, mode: 'single' }).next).toEqual(['c']);
  });
});

describe('form components', () => {
  it('ChoiceChips exposes the selected state', async () => {
    function Harness() {
      const [sel, setSel] = useState<string[]>([]);
      return <ChoiceChips options={OPTIONS} selected={sel} onChange={setSel} testIDPrefix="x" />;
    }
    await render(<Harness />);
    expect(screen.getByTestId('x-a')).not.toBeSelected();
    await fireEvent.press(screen.getByTestId('x-a'));
    expect(screen.getByTestId('x-a')).toBeSelected();
  });

  it('NumberStepper clamps to its limits', async () => {
    const onChange = jest.fn();
    await render(
      <NumberStepper label="Edad" value={18} min={18} max={20} onChange={onChange} testID="n" />,
    );
    expect(screen.getByLabelText('Reducir edad')).toBeDisabled();
    await fireEvent.press(screen.getByLabelText('Aumentar edad'));
    expect(onChange).toHaveBeenCalledWith(19);
  });

  it('TextField shows counter, helper and error', async () => {
    await render(
      <TextField
        label="Bio"
        value="hola"
        onChangeText={jest.fn()}
        maxLength={300}
        helper="Ayuda"
        error="Mal"
      />,
    );
    expect(screen.getByText('4/300')).toBeTruthy();
    expect(screen.getByText('Ayuda')).toBeTruthy();
    expect(screen.getByText('Mal')).toBeTruthy();
  });

  it('DateOfBirthField shows the declared age, never "verificada"', async () => {
    const year = String(new Date().getFullYear() - 30);
    await render(<DateOfBirthField value={{ day: '1', month: '1', year }} onChange={jest.fn()} />);
    expect(screen.getByText('30 años (edad declarada)')).toBeTruthy();
    expect(screen.queryByText(/verificada/i)).toBeNull();
  });

  it('StepProgress and collapsible FormSection are accessible', async () => {
    await render(
      <>
        <StepProgress current={2} total={7} />
        <FormSection title="Deporte" collapsible>
          <TextField label="Dentro" value="" onChangeText={jest.fn()} />
        </FormSection>
      </>,
    );
    expect(screen.getByLabelText('Paso 2 de 7')).toBeTruthy();
    const header = screen.getByRole('button', { name: 'Deporte' });
    expect(screen.queryByText('Dentro')).toBeNull();
    await fireEvent.press(header);
    expect(screen.getByText('Dentro')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Deporte' })).toBeExpanded();
  });
});
