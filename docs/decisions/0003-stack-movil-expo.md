# ADR 0003 — Móvil con Expo, Expo Router y TanStack Query

**Decisión.** React Native con Expo (SDK estable más reciente), TypeScript estricto, Expo Router (rutas por archivos en `src/app`), TanStack Query para estado remoto desde el inicio (los repositorios simulados ya son asíncronos), estado local con contexto React + AsyncStorage. Sin Redux/Zustand hasta que haya una necesidad real. Calidad: ESLint (`eslint-config-expo`), Prettier, Jest (`jest-expo`) + React Native Testing Library. E2E con Maestro en fases posteriores. Gestor de paquetes: npm con `package-lock.json`.

**Motivos.** Expo permite iOS, Android y web de desarrollo con una sola base, Expo Go para pruebas rápidas en dispositivo y EAS Build para publicar. Adoptar TanStack Query ya en Fase 1 evita reescribir pantallas al conectar la API.

**Consecuencias.** Funcionalidades nativas no incluidas en Expo Go requerirán *development builds* (EAS) más adelante. La versión web es solo para desarrollo.
