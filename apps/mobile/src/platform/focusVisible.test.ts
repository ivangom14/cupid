/* eslint-disable @typescript-eslint/no-require-imports */
import { renderHook, act } from '@testing-library/react-native';

type Mod = typeof import('./focusVisible.web');

const g = globalThis as unknown as Record<string, unknown>;

const handlers: Record<string, (() => void)[]> = {};
g.document = {
  addEventListener: (type: string, l: () => void) => {
    (handlers[type] ??= []).push(l);
  },
};
// Se carga una sola vez (con `document` simulado ya presente) para no duplicar React.
const mod: Mod = require('./focusVisible.web');
const fire = (type: string) => handlers[type]?.forEach((l) => l());

describe('focusVisible (web)', () => {
  it('usa :focus-visible del elemento cuando está disponible', () => {
    expect(mod.isKeyboardFocus({ matches: () => true }, 'pointer')).toBe(true);
    expect(mod.isKeyboardFocus({ matches: () => false }, 'keyboard')).toBe(false);
  });

  it('sin soporte de :focus-visible recurre a la modalidad de entrada', () => {
    const unsupported = {
      matches: () => {
        throw new Error('selector no soportado');
      },
    };
    expect(mod.isKeyboardFocus(unsupported, 'keyboard')).toBe(true);
    expect(mod.isKeyboardFocus(unsupported, 'pointer')).toBe(false);
    expect(mod.isKeyboardFocus(null, 'keyboard')).toBe(true);
  });

  it('el hook muestra el anillo solo con foco de teclado y lo quita al salir', async () => {
    const { result } = await renderHook(() => mod.useFocusVisible());
    expect(result.current.focusVisible).toBe(false);
    await act(async () =>
      result.current.focusProps.onFocus?.({ currentTarget: { matches: () => false } }),
    );
    expect(result.current.focusVisible).toBe(false); // clic o toque
    await act(async () =>
      result.current.focusProps.onFocus?.({ currentTarget: { matches: () => true } }),
    );
    expect(result.current.focusVisible).toBe(true); // teclado
    await act(async () => result.current.focusProps.onBlur?.({}));
    expect(result.current.focusVisible).toBe(false);
  });

  it('registra la modalidad: tecla => teclado, puntero => puntero', async () => {
    const noMatches = {};
    fire('keydown');
    const { result } = await renderHook(() => mod.useFocusVisible());
    await act(async () => result.current.focusProps.onFocus?.({ currentTarget: noMatches }));
    expect(result.current.focusVisible).toBe(true);
    fire('pointerdown');
    await act(async () => result.current.focusProps.onFocus?.({ currentTarget: noMatches }));
    expect(result.current.focusVisible).toBe(false);
  });
});
