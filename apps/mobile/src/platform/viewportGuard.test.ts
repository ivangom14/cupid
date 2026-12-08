/**
 * El preset de React Native de Jest no es compatible con `jest-environment-jsdom`, así que se
 * simulan `window` y `document` mínimos (solo lo que usa el módulo).
 */
/* eslint-disable @typescript-eslint/no-require-imports */
type Listener = (event: { target: { tagName: string } }) => void;

const g = globalThis as unknown as Record<string, unknown>;

describe('viewportGuard (web)', () => {
  let listeners: Listener[];
  let scrollTo: jest.Mock;
  let win: {
    scrollX: number;
    scrollY: number;
    scrollTo: jest.Mock;
    requestAnimationFrame: jest.Mock;
  };
  let uninstall: () => void;
  let install: () => () => void;
  const saved = { window: g.window, document: g.document };

  beforeEach(() => {
    listeners = [];
    scrollTo = jest.fn();
    win = {
      scrollX: 0,
      scrollY: 0,
      scrollTo,
      requestAnimationFrame: jest.fn((cb: () => void) => {
        cb();
        return 0;
      }),
    };
    g.window = win;
    g.document = {
      addEventListener: (_: string, l: Listener) => listeners.push(l),
      removeEventListener: (_: string, l: Listener) => {
        listeners = listeners.filter((x) => x !== l);
      },
    };
    jest.isolateModules(() => {
      install = require('./viewportGuard.web').installViewportGuard;
    });
    uninstall = install();
  });
  afterEach(() => {
    uninstall();
    g.window = saved.window;
    g.document = saved.document;
  });

  const focusOut = (tagName: string) => listeners.forEach((l) => l({ target: { tagName } }));

  it('restaura (0, 0) al salir de un campo con scroll residual', () => {
    win.scrollY = 120;
    focusOut('INPUT');
    expect(scrollTo).toHaveBeenCalledWith(0, 0);
  });

  it('también con scroll horizontal y en textarea/select', () => {
    win.scrollX = 8;
    focusOut('TEXTAREA');
    focusOut('SELECT');
    expect(scrollTo).toHaveBeenCalledTimes(2);
  });

  it('no hace nada si la ventana ya está en el origen', () => {
    focusOut('INPUT');
    expect(scrollTo).not.toHaveBeenCalled();
  });

  it('ignora focusout de elementos que no son campos', () => {
    win.scrollY = 50;
    focusOut('DIV');
    expect(scrollTo).not.toHaveBeenCalled();
  });

  it('se instala una sola vez (idempotente) y se puede retirar', () => {
    expect(install()).toBe(uninstall);
    expect(listeners).toHaveLength(1);
    win.scrollY = 50;
    focusOut('INPUT');
    expect(scrollTo).toHaveBeenCalledTimes(1);
    uninstall();
    expect(listeners).toHaveLength(0);
  });
});
