// PhotoManager con repositorio `api` (cuentas, Fase 4): cada operación pasa por el servidor y la
// lista solo cambia con su respuesta.
import { fireEvent, screen, waitFor } from '@testing-library/react-native';
import * as ImagePicker from 'expo-image-picker';
import { Platform } from 'react-native';
import { useState } from 'react';

import { createApiRepositories } from '@/data/api';
import type { MyPhoto } from '@/domain';
import { AuthError } from '@/domain/auth/types';
import { apiError, createFakeApi, photoMeta, type FakeApi } from '@/test/fakeApi';
import { renderWithProviders } from '@/test/utils';

import { PhotoManager } from './PhotoManager';

jest.mock('expo-image-picker', () => ({
  launchImageLibraryAsync: jest.fn(),
  launchCameraAsync: jest.fn(),
  requestCameraPermissionsAsync: jest.fn(),
}));
const launch = jest.mocked(ImagePicker.launchImageLibraryAsync);

const ACCOUNT = { kind: 'account', accountId: 'acc-a' } as const;
let latest: MyPhoto[] = [];

function Harness({ initial }: { initial: MyPhoto[] }) {
  const [photos, setPhotos] = useState(initial);
  return (
    <PhotoManager
      photos={photos}
      max={6}
      displayName="Ana"
      onChange={(next) => {
        latest = next;
        setPhotos(next);
      }}
    />
  );
}

async function setup(api: FakeApi = createFakeApi()) {
  const repositories = createApiRepositories(api.transport);
  const initial = await repositories.me.listPhotos();
  latest = initial;
  await renderWithProviders(<Harness initial={initial} />, {
    repositories,
    auth: { status: 'signedIn', scope: ACCOUNT },
  });
  return api;
}

const picked = (over: Partial<ImagePicker.ImagePickerAsset> = {}) =>
  ({
    canceled: false,
    assets: [
      {
        uri: 'file:///picked.jpg',
        width: 900,
        height: 1200,
        mimeType: 'image/jpeg',
        fileSize: 2000,
        ...over,
      },
    ],
  }) as ImagePicker.ImagePickerResult;

async function withWeb(fn: () => Promise<void>) {
  const os = jest.replaceProperty(Platform, 'OS', 'web');
  try {
    await fn();
  } finally {
    os.restore();
  }
}

async function addPhoto(slot = 0) {
  await fireEvent.press(screen.getByTestId(`photo-manager-slot-${slot}`));
  await screen.findByTestId('crop-editor');
  await fireEvent.press(screen.getByTestId('crop-editor-save'));
}

beforeEach(() => {
  launch.mockReset();
});

describe('PhotoManager (api)', () => {
  it('has no sample photos (retired with the demo) and says photos are private to the account', async () => {
    await setup();
    expect(screen.queryByTestId('photo-manager-demo-samples')).toBeNull();
    expect(screen.queryByText(/fotos de prueba|demo/i)).toBeNull();
    expect(screen.getByText('Tus fotos se guardan de forma privada en tu cuenta.')).toBeTruthy();
  });

  it('shows «Subiendo… N %» then «Procesando…», and only then adds the server photo', async () => {
    await withWeb(async () => {
      const api = createFakeApi();
      api.uploadProgress = [0.4];
      launch.mockResolvedValue(picked());
      await setup(api);
      const gate = api.hold('GET /me/photos');
      await addPhoto();
      expect(await screen.findByText('Subiendo… 40 %')).toBeTruthy();
      expect(latest).toHaveLength(0); // la lista no cambia hasta que el servidor confirma
      gate.release();
      await waitFor(() => expect(latest).toHaveLength(1));
      expect(latest[0]?.ref.kind).toBe('remote');
      expect(screen.queryByText(/Subiendo/)).toBeNull();
      expect(screen.getByText(/^Foto añadida/)).toBeTruthy();
    });
  });

  it('shows «Procesando…» once the transfer is done', async () => {
    await withWeb(async () => {
      const api = createFakeApi();
      api.uploadProgress = [1];
      launch.mockResolvedValue(picked());
      await setup(api);
      const gate = api.hold('GET /me/photos');
      await addPhoto();
      expect(await screen.findByText('Procesando…')).toBeTruthy();
      gate.release();
      await waitFor(() => expect(latest).toHaveLength(1));
    });
  });

  it('upload error offers Reintentar (same clientUploadId, no duplicate) and Descartar', async () => {
    await withWeb(async () => {
      const api = createFakeApi();
      api.failNext('PUT /api/v1/me/photos/', new AuthError({ kind: 'network' }));
      launch.mockResolvedValue(picked());
      await setup(api);
      await addPhoto();
      expect(await screen.findByText('Error al subir')).toBeTruthy();
      expect(screen.getByText('Sin conexión. Comprueba tu red e inténtalo de nuevo.')).toBeTruthy();
      await fireEvent.press(screen.getByTestId('photo-manager-upload-retry-0'));
      await waitFor(() => expect(latest).toHaveLength(1));
      const ids = api.calls
        .filter((c) => c.method === 'POST')
        .map((c) => (c.body as { clientUploadId: string }).clientUploadId);
      expect(ids).toHaveLength(2);
      expect(ids[0]).toBe(ids[1]);
      expect(api.photos).toHaveLength(1);
    });
  });

  it('Descartar removes the failed card without touching the list', async () => {
    await withWeb(async () => {
      const api = createFakeApi();
      api.failNext('PUT /api/v1/me/photos/', apiError(413, 'file_too_large'));
      launch.mockResolvedValue(picked({ fileSize: undefined }));
      await setup(api);
      await addPhoto();
      expect(await screen.findByText('La foto pesa demasiado: el máximo es 10 MB.')).toBeTruthy();
      await fireEvent.press(screen.getByTestId('photo-manager-upload-discard-0'));
      await waitFor(() => expect(screen.queryByText('Error al subir')).toBeNull());
      expect(latest).toHaveLength(0);
    });
  });

  it('cancelling an in-flight upload removes the card and leaves the list as it was', async () => {
    await withWeb(async () => {
      const api = createFakeApi();
      api.uploadHangs = true;
      launch.mockResolvedValue(picked());
      await setup(api);
      await addPhoto();
      await fireEvent.press(await screen.findByTestId('photo-manager-upload-cancel-0'));
      await waitFor(() => expect(screen.queryByTestId('photo-manager-upload-0')).toBeNull());
      expect(latest).toHaveLength(0);
    });
  });

  it('a failed replacement keeps the previous photo and its card', async () => {
    await withWeb(async () => {
      const api = createFakeApi({ photos: [photoMeta('old', 0)] });
      api.failNext('PUT /api/v1/me/photos/', new AuthError({ kind: 'timeout' }));
      launch.mockResolvedValue(picked());
      await setup(api);
      await fireEvent.press(screen.getByTestId('photo-manager-more-0'));
      await fireEvent.press(await screen.findByTestId('photo-manager-action-replace'));
      await screen.findByTestId('crop-editor');
      await fireEvent.press(screen.getByTestId('crop-editor-save'));
      expect(await screen.findByText('Error al subir')).toBeTruthy();
      expect(latest.map((p) => p.id)).toEqual(['old']);
      expect(api.photos.map((p) => p.id)).toEqual(['old']);
    });
  });

  it('the crop returned as null after uploading with one asks to review it', async () => {
    await withWeb(async () => {
      const api = createFakeApi();
      launch.mockResolvedValue(picked());
      await setup(api); // el servidor falso devuelve crop: null
      await addPhoto();
      expect(
        await screen.findByText(
          /no hemos podido guardar el encuadre\. Revísalo en «Ajustar encuadre»/,
        ),
      ).toBeTruthy();
    });
  });

  it('primary and reorder go through the server and the list follows its answer', async () => {
    const api = createFakeApi({
      photos: [photoMeta('a', 0), photoMeta('b', 1), photoMeta('c', 2)],
    });
    await setup(api);
    await fireEvent.press(screen.getByTestId('photo-manager-more-2'));
    await fireEvent.press(await screen.findByTestId('photo-manager-action-primary'));
    await waitFor(() => expect(latest.map((p) => p.id)).toEqual(['c', 'a', 'b']));
    expect(api.calls.find((c) => c.path === '/me/photos/order')?.body).toEqual({
      photoIds: ['c', 'a', 'b'],
    });
  });

  it('adjusting the crop calls updatePhotoCrop and shows the stored crop', async () => {
    const api = createFakeApi({ photos: [photoMeta('a', 0)] });
    await setup(api);
    await fireEvent.press(screen.getByTestId('photo-manager-more-0'));
    await fireEvent.press(await screen.findByTestId('photo-manager-action-adjust'));
    await screen.findByTestId('crop-editor');
    await fireEvent.press(screen.getByTestId('crop-editor-zoom-in'));
    await fireEvent.press(screen.getByTestId('crop-editor-save'));
    await waitFor(() => expect(latest[0]?.crop).toBeDefined());
    expect(api.calls.some((c) => c.method === 'PATCH' && c.path === '/me/photos/a')).toBe(true);
    expect(api.photos[0]?.crop).not.toBeNull();
  });

  it('delete only removes the photo when the server confirms; a failure keeps it with a message', async () => {
    const api = createFakeApi({ photos: [photoMeta('a', 0), photoMeta('b', 1)] });
    await setup(api);
    api.failNext('DELETE /me/photos/a', new AuthError({ kind: 'network' }));
    await fireEvent.press(screen.getByTestId('photo-manager-more-0'));
    await fireEvent.press(await screen.findByTestId('photo-manager-action-delete'));
    await fireEvent.press(await screen.findByTestId('photo-manager-delete-confirm'));
    expect(
      await screen.findByText('Sin conexión. Comprueba tu red e inténtalo de nuevo.'),
    ).toBeTruthy();
    expect(latest.map((p) => p.id)).toEqual(['a', 'b']);
    await fireEvent.press(screen.getByTestId('photo-manager-more-0'));
    await fireEvent.press(await screen.findByTestId('photo-manager-action-delete'));
    await fireEvent.press(await screen.findByTestId('photo-manager-delete-confirm'));
    await waitFor(() => expect(latest.map((p) => p.id)).toEqual(['b']));
  });

  it('a HEIC photo gets a clear message and never starts an upload', async () => {
    await withWeb(async () => {
      const api = createFakeApi();
      launch.mockResolvedValue(picked({ uri: 'file:///x.heic', mimeType: 'image/heic' }));
      await setup(api);
      await fireEvent.press(screen.getByTestId('photo-manager-slot-0'));
      expect(await screen.findByText(/formato HEIC/)).toBeTruthy();
      expect(api.calls.filter((c) => c.method === 'POST')).toHaveLength(0);
    });
  });
});
