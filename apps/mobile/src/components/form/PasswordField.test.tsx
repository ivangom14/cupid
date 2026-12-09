import { fireEvent, render, screen } from '@testing-library/react-native';

import { PasswordField } from './PasswordField';

describe('PasswordField', () => {
  it('oculta por defecto y alterna con un botón accesible', async () => {
    await render(
      <PasswordField
        label="Contraseña"
        purpose="new"
        value="secreto"
        onChangeText={() => undefined}
        testID="pw"
      />,
    );
    const input = screen.getByTestId('pw');
    expect(input.props.secureTextEntry).toBe(true);
    await fireEvent.press(screen.getByRole('button', { name: 'Mostrar contraseña' }));
    expect(screen.getByTestId('pw').props.secureTextEntry).toBe(false);
    expect(screen.getByRole('button', { name: 'Ocultar contraseña' })).toBeTruthy();
  });

  it('autocompletado para gestores según el propósito', async () => {
    const { rerender } = await render(
      <PasswordField
        label="C"
        purpose="current"
        value=""
        onChangeText={() => undefined}
        testID="pw"
      />,
    );
    expect(screen.getByTestId('pw').props.autoComplete).toBe('current-password');
    expect(screen.getByTestId('pw').props.textContentType).toBe('password');
    await rerender(
      <PasswordField label="C" purpose="new" value="" onChangeText={() => undefined} testID="pw" />,
    );
    expect(screen.getByTestId('pw').props.autoComplete).toBe('new-password');
    expect(screen.getByTestId('pw').props.textContentType).toBe('newPassword');
  });

  it('muestra el error', async () => {
    await render(
      <PasswordField
        label="C"
        purpose="new"
        value=""
        onChangeText={() => undefined}
        error="Mal"
        testID="pw"
      />,
    );
    expect(screen.getByText('Mal')).toBeTruthy();
  });
});
