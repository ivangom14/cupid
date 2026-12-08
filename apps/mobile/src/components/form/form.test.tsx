import { fireEvent, render, screen } from '@testing-library/react-native';
import { useState } from 'react';

import {
  ChoiceChips,
  DateOfBirthField,
  FormSection,
  NumberStepper,
  OptionRows,
  SelectField,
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

  it('DateOfBirthField keeps an impossible day visible and offers only valid days', async () => {
    const onChange = jest.fn();
    const year = String(new Date().getFullYear() - 30);
    await render(
      <DateOfBirthField
        value={{ day: '31', month: '2', year }}
        onChange={onChange}
        error="Ese día no existe en febrero"
        testID="dob"
      />,
    );
    expect(screen.getByTestId('dob-day')).toHaveAccessibilityValue({ text: '31' });
    expect(screen.getByTestId('dob-month')).toHaveAccessibilityValue({ text: 'Febrero' });
    expect(screen.getByText('Ese día no existe en febrero')).toBeTruthy();
    expect(screen.queryByText(/edad declarada/)).toBeNull();
    await fireEvent.press(screen.getByTestId('dob-day'));
    // Febrero: 1–28 o 29 (según el año) y, además, el 31 ya elegido (no se corrige).
    expect(screen.getByTestId('dob-day-option-28')).toBeTruthy();
    expect(screen.queryByTestId('dob-day-option-30')).toBeNull();
    expect(screen.getByTestId('dob-day-option-31')).toBeSelected();
    await fireEvent.press(screen.getByTestId('dob-day-option-28'));
    expect(onChange).toHaveBeenCalledWith({ day: '28', month: '2', year });
  });

  it('DateOfBirthField writes month names in Spanish and years in descending order', async () => {
    const onChange = jest.fn();
    await render(
      <DateOfBirthField
        value={{ day: '', month: '', year: '' }}
        onChange={onChange}
        today={new Date(2026, 5, 15)}
        testID="dob"
      />,
    );
    await fireEvent.press(screen.getByTestId('dob-month'));
    expect(screen.getByText('Septiembre')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('dob-month-option-9'));
    expect(onChange).toHaveBeenCalledWith({ day: '', month: '9', year: '' });
    await fireEvent.press(screen.getByTestId('dob-year'));
    expect(screen.getByTestId('dob-year-option-2008')).toBeTruthy();
    expect(screen.getByTestId('dob-year-option-1927')).toBeTruthy();
    expect(screen.queryByTestId('dob-year-option-2009')).toBeNull();
  });

  it('SelectField opens a list, marks the selected option and closes on choosing', async () => {
    const onChange = jest.fn();
    await render(
      <SelectField
        label="Mes"
        placeholder="Elige"
        value="2"
        options={[
          { value: '1', label: 'Enero' },
          { value: '2', label: 'Febrero' },
        ]}
        onChange={onChange}
        error="Mal"
        testID="sel"
      />,
    );
    expect(screen.getByText('Febrero')).toBeTruthy();
    expect(screen.getByText('Mal')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('sel'));
    expect(screen.getByTestId('sel-option-2')).toBeSelected();
    expect(screen.getByTestId('sel-option-1')).not.toBeSelected();
    await fireEvent.press(screen.getByTestId('sel-option-1'));
    expect(onChange).toHaveBeenCalledWith('1');
    expect(screen.queryByTestId('sel-option-1')).toBeNull();
  });

  it('OptionRows: radio and checkbox rows expose the checked state', async () => {
    const onPress = jest.fn();
    await render(
      <>
        <OptionRows
          mode="radio"
          options={[
            { id: 'a', label: 'Una' },
            { id: 'b', label: 'Otra' },
          ]}
          selected={['a']}
          onPress={onPress}
          accessibilityLabel="Tu género"
          testIDPrefix="g"
        />
        <OptionRows
          mode="checkbox"
          options={[{ id: 'x', label: 'Equis' }]}
          selected={['x']}
          onPress={onPress}
          accessibilityLabel="Varias"
          testIDPrefix="c"
        />
      </>,
    );
    expect(screen.getByTestId('g-a').props.accessibilityRole).toBe('radio');
    expect(screen.getByTestId('g-a')).toBeChecked();
    expect(screen.getByTestId('g-b')).not.toBeChecked();
    expect(screen.getByTestId('c-x').props.accessibilityRole).toBe('checkbox');
    expect(screen.getByTestId('c-x')).toBeChecked();
    await fireEvent.press(screen.getByTestId('g-b'));
    expect(onPress).toHaveBeenCalledWith('b');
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
