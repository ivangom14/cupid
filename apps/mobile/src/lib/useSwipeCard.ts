import { useCallback, useEffect, useRef } from 'react';
import { Platform, type ViewStyle } from 'react-native';
import { usePanGesture } from 'react-native-gesture-handler';
import {
  Extrapolation,
  interpolate,
  useAnimatedStyle,
  useSharedValue,
  withSpring,
  withTiming,
} from 'react-native-reanimated';
import { scheduleOnRN } from 'react-native-worklets';

import { motion } from '@/design';
import { useReducedMotion } from '@/lib/motion';

import { resolveSwipe, type SwipeDirection } from './swipe';

/** Margen tras soltar durante el que un «tap» se considera parte del arrastre. */
const DRAG_TAP_GUARD_MS = 180;
/** Desplazamiento (px) a partir del cual la tarjeta de debajo ya se ve entera. */
const UNDER_REVEAL_PX = 24;

export const swipeTouchAction = Platform.select({
  web: { touchAction: 'pan-y' } as ViewStyle,
});

interface Options {
  /** Ancho de la tarjeta (px): define el umbral y la rotación. */
  width: number;
  /** Se llama (hilo JS) cuando el gesto supera el umbral. */
  onSwipe: (direction: SwipeDirection) => void;
  /** testID del gesto (pruebas). */
  testID?: string;
}

/**
 * Animación y gesto de la tarjeta. El gesto solo decide; la salida animada y la decisión real
 * las hace el llamador con `animateOut`, igual para gesto, botones y teclado.
 */
export function useSwipeCard({ width, onSwipe, testID = 'swipe-pan' }: Options) {
  const reduced = useReducedMotion();
  const x = useSharedValue(0);
  const y = useSharedValue(0);
  const appear = useSharedValue(1);
  const locked = useSharedValue(false);
  const draggingRef = useRef(false);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const onSwipeRef = useRef(onSwipe);
  useEffect(() => {
    onSwipeRef.current = onSwipe;
  }, [onSwipe]);

  useEffect(
    () => () => {
      if (timerRef.current) clearTimeout(timerRef.current);
    },
    [],
  );

  const emit = useCallback((direction: SwipeDirection) => onSwipeRef.current(direction), []);
  const markDrag = useCallback(() => {
    if (timerRef.current) clearTimeout(timerRef.current);
    draggingRef.current = true;
  }, []);
  const releaseDrag = useCallback(() => {
    if (timerRef.current) clearTimeout(timerRef.current);
    timerRef.current = setTimeout(() => {
      draggingRef.current = false;
    }, DRAG_TAP_GUARD_MS);
  }, []);

  const pan = usePanGesture({
    testID,
    activeOffsetX: [-12, 12],
    failOffsetY: [-12, 12],
    // Un segundo dedo antes de activar hace fallar el gesto: no se vota con un gesto multitáctil.
    maxPointers: 1,
    onActivate: () => {
      'worklet';
      scheduleOnRN(markDrag);
    },
    onUpdate: (e) => {
      'worklet';
      if (!locked.get()) x.set(e.translationX);
    },
    onDeactivate: (e) => {
      'worklet';
      if (locked.get()) return;
      // Un gesto cancelado (sistema, otro dedo, pérdida de foco) nunca decide: la tarjeta vuelve.
      if (e.canceled) {
        x.set(withSpring(0, motion.spring));
        return;
      }
      const decision = resolveSwipe(e.translationX, e.velocityX, width);
      if (decision) scheduleOnRN(emit, decision);
      else x.set(withSpring(0, motion.spring));
    },
    onFinalize: () => {
      'worklet';
      scheduleOnRN(releaseDrag);
    },
  });

  /** Saca la tarjeta de pantalla hacia `direction` y avisa al terminar. */
  const animateOut = useCallback(
    (direction: SwipeDirection, done: () => void) => {
      locked.set(true);
      const finish = (finished?: boolean) => {
        'worklet';
        if (finished) scheduleOnRN(done);
      };
      if (reduced) {
        appear.set(withTiming(0, { duration: motion.fast }, finish));
      } else {
        const far = width * 1.4;
        x.set(
          withTiming(
            direction === 'right' ? far : -far,
            { duration: motion.swipe.exitDuration },
            finish,
          ),
        );
      }
    },
    [appear, locked, reduced, width, x],
  );

  /** Oculta la tarjeta (antes de cambiar de par sin salida animada, p. ej. al deshacer). */
  const hide = useCallback(() => {
    locked.set(true);
    x.set(0);
    y.set(0);
    appear.set(0);
  }, [appear, locked, x, y]);

  /** Entrada de la tarjeta actual: suave (deshacer, reintento) o inmediata (`instant`, tras avanzar). */
  const enter = useCallback(
    (instant = false) => {
      x.set(0);
      y.set(0);
      if (instant) {
        // El siguiente par ya estaba visible debajo: aparece sin transición para no parpadear.
        appear.set(1);
      } else {
        appear.set(0);
        appear.set(withTiming(1, { duration: reduced ? motion.fast : motion.base }));
      }
      locked.set(false);
    },
    [appear, locked, reduced, x, y],
  );

  const cardStyle = useAnimatedStyle(() => ({
    opacity: appear.get(),
    transform: [
      { translateX: x.get() },
      { translateY: y.get() },
      {
        rotate: `${
          reduced
            ? 0
            : interpolate(
                x.get(),
                [-width, width],
                [-motion.swipe.maxRotationDeg, motion.swipe.maxRotationDeg],
              )
        }deg`,
      },
      { scale: reduced ? 1 : 0.94 + 0.06 * appear.get() },
    ],
  }));
  /**
   * Tarjeta de debajo (el par siguiente): invisible mientras la actual está quieta, para que sus
   * bordes, fotos o frase no asomen detrás; aparece en cuanto la actual se mueve o se desvanece.
   */
  const underStyle = useAnimatedStyle(() => ({
    opacity: Math.max(
      interpolate(Math.abs(x.get()), [0, UNDER_REVEAL_PX], [0, 1], Extrapolation.CLAMP),
      1 - appear.get(),
    ),
  }));
  const rightStamp = useAnimatedStyle(() => ({
    opacity: interpolate(
      x.get(),
      [0, width * motion.swipe.thresholdRatio],
      [0, 1],
      Extrapolation.CLAMP,
    ),
  }));
  const leftStamp = useAnimatedStyle(() => ({
    opacity: interpolate(
      x.get(),
      [-width * motion.swipe.thresholdRatio, 0],
      [1, 0],
      Extrapolation.CLAMP,
    ),
  }));

  return {
    pan,
    cardStyle,
    underStyle,
    rightStamp,
    leftStamp,
    animateOut,
    enter,
    hide,
    /** true mientras se arrastra (y un instante después): ignora taps de los hijos. */
    wasDragged: () => draggingRef.current,
  };
}
