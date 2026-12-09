import type { ExpoConfig } from 'expo/config';

import brand from './src/config/brand.json';

const appleSignIn = process.env.EXPO_PUBLIC_APPLE_SIGN_IN === 'true';

const config: ExpoConfig = {
  name: brand.name,
  slug: brand.slug,
  scheme: brand.scheme,
  version: '0.1.0',
  orientation: 'portrait',
  icon: './assets/icon.png',
  userInterfaceStyle: 'light',
  backgroundColor: brand.colors.background,
  plugins: [
    'expo-router',
    'expo-secure-store',
    [
      'expo-image-picker',
      {
        photosPermission: 'cupii usa tus fotos solo para tu perfil de prueba en este dispositivo.',
        cameraPermission: 'cupii usa la cámara solo cuando decides hacer una foto para tu perfil.',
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
};

export default config;
