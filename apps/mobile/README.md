# cupii mobile

Expo (React Native + web) app. Phase 1: synthetic data only.

```
cp .env.example .env
npm install
npm run web        # web dev
npm start          # Expo dev server (Android/iOS via Expo Go)
npm run lint && npm run typecheck && npm run format:check
npm test           # jest; npm run test:ci for coverage
npm run export:web # static web build into dist/
```

## Build configuration

`expo start` and Jest work without variables (development defaults). Any compiled bundle
(`__DEV__ = false`: `expo export`, APK/IPA, OTA update) needs `EXPO_PUBLIC_APP_ENV` set explicitly,
otherwise the app throws at startup instead of silently using mock data and `localhost`.

Release (production) build:

```
EXPO_PUBLIC_APP_ENV=production \
EXPO_PUBLIC_DATA_SOURCE=api \
EXPO_PUBLIC_API_URL=https://api.example.com \
npx expo export --platform web --clear
```

`app.config.ts` rejects the build early when `APP_ENV` is `production`/`staging` with an invalid
configuration, or when an EAS profile other than `development` has no valid configuration. A local
export used for tests needs `EXPO_PUBLIC_APP_ENV=test` (or `development`). CI only checks that the
bundle compiles, so it exports without variables: that artifact is not runnable by design.
