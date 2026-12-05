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
