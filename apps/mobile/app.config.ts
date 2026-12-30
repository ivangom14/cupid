import type { ExpoConfig } from 'expo/config';

import brand from './src/config/brand.json';

// Build para publicar (staging/producción, o un perfil de EAS que no sea de desarrollo): la
// configuración se valida ya al compilar, con las mismas reglas que `parseEnv` al arrancar (Expo no
// puede importar módulos TS desde aquí; `appConfig.test.ts` comprueba que coinciden).
function assertReleaseConfig(): void {
  const appEnv = process.env.EXPO_PUBLIC_APP_ENV ?? '';
  const profile = process.env.EAS_BUILD_PROFILE;
  if (profile && profile !== 'development' && !appEnv) {
    throw new Error('EXPO_PUBLIC_APP_ENV is required in release builds.');
  }
  const dataSource = process.env.EXPO_PUBLIC_DATA_SOURCE;
  if (dataSource && dataSource !== 'api') {
    throw new Error(
      'EXPO_PUBLIC_DATA_SOURCE was retired in phase 14: the app always uses the API.',
    );
  }
  if (appEnv !== 'production' && appEnv !== 'staging') return;
  const apiUrl = process.env.EXPO_PUBLIC_API_URL ?? '';
  if (!/^https:\/\/[^/]+/i.test(apiUrl)) {
    throw new Error(`EXPO_PUBLIC_API_URL must be an https URL when APP_ENV=${appEnv}.`);
  }
  if (appEnv !== 'production') return;
  if (/^https:\/\/(localhost|127\.|0\.0\.0\.0|\[::1\])/i.test(apiUrl)) {
    throw new Error('EXPO_PUBLIC_API_URL cannot point to localhost in production.');
  }
}
assertReleaseConfig();

const appleSignIn = process.env.EXPO_PUBLIC_APPLE_SIGN_IN === 'true';

// Google (Fase 14): la redirección nativa usa el esquema invertido del client ID de cada plataforma.
const reverse = (id: string | undefined) => (id ? id.split('.').reverse().join('.') : null);
const googleIosScheme = reverse(process.env.EXPO_PUBLIC_GOOGLE_IOS_CLIENT_ID);
const googleAndroidScheme = reverse(process.env.EXPO_PUBLIC_GOOGLE_ANDROID_CLIENT_ID);

// Proyecto de EAS (push). Sin él la app no puede obtener un token push.
const easProjectId = process.env.EXPO_PUBLIC_EAS_PROJECT_ID;

const config: ExpoConfig = {
  name: brand.name,
  slug: brand.slug,
  scheme: [brand.scheme, ...[googleIosScheme, googleAndroidScheme].filter((x) => x !== null)],
  version: '0.1.0',
  orientation: 'portrait',
  icon: './assets/icon.png',
  userInterfaceStyle: 'light',
  backgroundColor: brand.colors.background,
  plugins: [
    'expo-router',
    'expo-secure-store',
    'expo-notifications',
    'expo-web-browser',
    [
      'expo-image-picker',
      {
        photosPermission:
          'cupii accede a las fotos que elijas para tu perfil. Si tienes cuenta, se suben a nuestros servidores y las ven las personas a las que se muestra tu perfil.',
        cameraPermission:
          'cupii usa la cámara solo cuando decides hacer una foto para tu perfil. Si tienes cuenta, la foto se sube a nuestros servidores.',
        microphonePermission: false,
      },
    ],
  ],
  ios: {
    supportsTablet: true,
    bundleIdentifier: brand.bundleId,
    ...(appleSignIn ? { usesAppleSignIn: true } : {}),
  },
  android: {
    package: brand.bundleId,
    adaptiveIcon: {
      backgroundColor: '#E6F4FE',
      foregroundImage: './assets/android-icon-foreground.png',
      backgroundImage: './assets/android-icon-background.png',
      monochromeImage: './assets/android-icon-monochrome.png',
    },
    predictiveBackGestureEnabled: false,
  },
  web: { favicon: './assets/favicon.png', bundler: 'metro' },
  ...(easProjectId ? { extra: { eas: { projectId: easProjectId } } } : {}),
};

export default config;
