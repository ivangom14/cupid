/**
 * Regresión del error «Cannot find single active touch.» (Safari de iPhone, desarrollo).
 *
 * react-native-web 0.21.4 normaliza `Touch.identifier` con `id % 20`. Safari usa identificadores
 * grandes, así que dos dedos con ids que coinciden módulo 20 (1003 y 1023) comparten hueco en
 * `touchBank`; al levantar uno, el otro queda inactivo. Se corrige con `patches/react-native-web+*.patch`
 * (asignación estable de huecos por identificador real). Estas pruebas fallan sin ese parche.
 */
/* eslint-disable @typescript-eslint/no-require-imports */

interface FakeTouch {
  identifier: number;
  pageX: number;
  pageY: number;
  clientX: number;
  clientY: number;
  force: number;
  target: object;
}

const target = {};
const touch = (identifier: number, x = 10): FakeTouch => ({
  identifier,
  pageX: x,
  pageY: 20,
  clientX: x,
  clientY: 20,
  force: 0,
  target,
});

function domTouchEvent(type: string, touches: FakeTouch[], changedTouches: FakeTouch[]) {
  return { type, touches, changedTouches, timeStamp: 1, defaultPrevented: false, eventPhase: 2 };
}

type Create = (e: object, s: object) => { nativeEvent: { touches: unknown[] } };

/** El interop de Babel en jest-expo entrega la función directamente o bajo `.default`. */
function loadCreateResponderEvent(): Create {
  const m = require('react-native-web/dist/cjs/modules/useResponderEvents/createResponderEvent');
  return (m.default ?? m) as Create;
}

function setup() {
  let createResponderEvent: Create;
  let Store: new () => {
    recordTouchTrack: (t: string, n: unknown) => void;
    touchHistory: { indexOfSingleActiveTouch: number; numberActiveTouches: number };
  };
  jest.isolateModules(() => {
    createResponderEvent = loadCreateResponderEvent();
    Store =
      require('react-native-web/dist/cjs/modules/useResponderEvents/ResponderTouchHistoryStore').ResponderTouchHistoryStore;
  });
  const store = new Store!();
  const send = (type: string, touches: FakeTouch[], changed: FakeTouch[]) => {
    const ev = createResponderEvent!(domTouchEvent(type, touches, changed), store);
    store.recordTouchTrack(type, ev.nativeEvent);
    return ev;
  };
  return { store, send };
}

describe('identificadores táctiles grandes (Safari)', () => {
  let errorSpy: jest.SpyInstance;
  beforeEach(() => {
    errorSpy = jest.spyOn(console, 'error').mockImplementation(() => undefined);
  });
  afterEach(() => errorSpy.mockRestore());

  it('dos dedos con ids que coinciden módulo 20: al levantar uno, el otro sigue activo', () => {
    const { store, send } = setup();
    const a = touch(1003);
    const b = touch(1023, 50);
    send('touchstart', [a], [a]);
    send('touchstart', [a, b], [b]);
    expect(store.touchHistory.numberActiveTouches).toBe(2);
    const afterEnd = send('touchend', [b], [a]);

    expect(errorSpy).not.toHaveBeenCalled();
    expect(store.touchHistory.numberActiveTouches).toBe(1);
    const bSlot = (afterEnd.nativeEvent.touches[0] as { identifier: number }).identifier;
    expect(store.touchHistory.indexOfSingleActiveTouch).toBe(bSlot);
    const bank = (store.touchHistory as unknown as { touchBank: { touchActive: boolean }[] })
      .touchBank;
    expect(bank[bSlot]?.touchActive).toBe(true);
  });

  it('el end de un dedo aún se mapea a su hueco y no desactiva al otro', () => {
    const { store, send } = setup();
    const a = touch(2001);
    const b = touch(3001);
    send('touchstart', [a], [a]);
    send('touchstart', [a, b], [b]);
    send('touchend', [a], [b]);
    expect(errorSpy).not.toHaveBeenCalled();
    send('touchend', [], [a]);
    expect(errorSpy).not.toHaveBeenCalled();
    expect(store.touchHistory.numberActiveTouches).toBe(0);
  });

  it('un gesto nuevo tras liberar los dedos funciona (huecos reutilizados)', () => {
    const { store, send } = setup();
    for (let i = 0; i < 30; i += 1) {
      const t = touch(5000 + i * 7);
      send('touchstart', [t], [t]);
      send('touchend', [], [t]);
    }
    expect(errorSpy).not.toHaveBeenCalled();
    expect(store.touchHistory.numberActiveTouches).toBe(0);
  });

  it('identificadores pequeños y eventos de ratón conservan su comportamiento', () => {
    const { store, send } = setup();
    const a = touch(0);
    const b = touch(1, 40);
    send('touchstart', [a], [a]);
    send('touchstart', [a, b], [b]);
    const ev = send('touchend', [b], [a]);
    expect((ev.nativeEvent.touches[0] as { identifier: number }).identifier).toBe(1);
    expect(store.touchHistory.indexOfSingleActiveTouch).toBe(1);
    expect(errorSpy).not.toHaveBeenCalled();

    const mouse = { type: 'mousedown', clientX: 5, clientY: 6, pageX: 5, pageY: 6, target };
    const mev = createMouse(mouse);
    expect((mev.nativeEvent as unknown as { identifier: number }).identifier).toBe(0);
  });
});

function createMouse(domEvent: object) {
  let create: Create;
  jest.isolateModules(() => {
    create = loadCreateResponderEvent();
  });
  return create!(domEvent, { touchHistory: {} });
}
