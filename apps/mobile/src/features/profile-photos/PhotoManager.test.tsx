import { Platform } from 'react-native';
import { fireEvent, screen, waitFor, within } from '@testing-library/react-native';
import * as ImagePicker from 'expo-image-picker';
import { useState } from 'react';

import { PhotoGallery } from '@/components';
import type { MyPhoto } from '@/domain';
import { renderWithProviders } from '@/test/utils';

import { PhotoManager } from './PhotoManager';
import { photosAsProfile } from './photoProfile';
import { resolveMimeType } from './photoSources';

jest.mock('expo-image-picker', () => ({ launchImageLibraryAsync: jest.fn() }));
const launch = jest.mocked(ImagePicker.launchImageLibraryAsync);

const device = (id: string): MyPhoto => ({
  id,
  ref: { kind: 'device', uri: `file:///${id}.jpg` },
  source: { uri: `file:///${id}.jpg` },
  width: 800,
  height: 1000,
  mimeType: 'image/jpeg',
  byteSize: 1000,
  processingStatus: 'ready',
  moderationStatus: 'not_reviewed',
});

let latest: MyPhoto[] = [];
function Harness({ initial, max = 6 }: { initial: MyPhoto[]; max?: number }) {
  const [photos, setPhotos] = useState(initial);
  return (
    <PhotoManager
      photos={photos}
      max={max}
      displayName="Ana"
      onChange={(next) => {
        latest = next;
        setPhotos(next);
      }}
    />
  );
}
async function renderHarness(initial: MyPhoto[], max = 6) {
  latest = initial;
  return renderWithProviders(<Harness initial={initial} max={max} />);
}
const order = () => latest.map((p) => p.id).join(',');
const press = async (name: string) => fireEvent.press(await screen.findByRole('button', { name }));

const asset = (over: Partial<ImagePicker.ImagePickerAsset> = {}) =>
  ({
    uri: 'file:///picked.jpg',
    width: 900,
    height: 1200,
    mimeType: 'image/jpeg',
    fileSize: 2000,
    ...over,
  }) as ImagePicker.ImagePickerAsset;
const pickResult = (a?: ImagePicker.ImagePickerAsset): ImagePicker.ImagePickerResult =>
  a ? { canceled: false, assets: [a] } : { canceled: true, assets: null };

beforeEach(() => {
  launch.mockReset();
  latest = [];
});

describe('PhotoManager', () => {
  it('shows count, privacy note and the main badge', async () => {
    await renderHarness([device('a'), device('b')]);
    expect(screen.getByText('2 de 6')).toBeTruthy();
    expect(screen.getByText('Tus fotos se quedan en este dispositivo (demo)')).toBeTruthy();
    expect(screen.getByText('Principal')).toBeTruthy();
    expect(screen.getAllByRole('button', { name: /Hueco libre/ })).toHaveLength(4);
  });

  it('adds a sample photo, labelled as fictitious, and marks it as added', async () => {
    await renderHarness([]);
    await press('Añadir foto');
    await press('Fotos de prueba (ficticias)');
    expect(await screen.findByText(/no de personas reales/)).toBeTruthy();
    await fireEvent.press(await screen.findByTestId('photo-manager-sample-0'));
    expect(latest).toHaveLength(1);
    expect(latest[0]?.ref.kind).toBe('sample');
    expect(screen.getByText('Foto añadida. Ahora tienes 1 de 6.')).toBeTruthy();
    await press('Añadir foto');
    await press('Fotos de prueba (ficticias)');
    await screen.findByTestId('photo-manager-samples');
    expect(
      screen.getByRole('button', { name: 'Foto de prueba 1, ficticia, ya añadida' }),
    ).toBeDisabled();
  });

  it('does not exceed max', async () => {
    await renderHarness([device('a'), device('b')], 2);
    expect(screen.getByRole('button', { name: 'Añadir foto' })).toBeDisabled();
    expect(screen.getByText('Has llegado al máximo de 2 fotos.')).toBeTruthy();
    expect(latest).toHaveLength(2);
  });

  it('adds a photo from the device after validating it', async () => {
    launch.mockResolvedValue(pickResult(asset({ mimeType: 'image/jpg' })));
    await renderHarness([]);
    await press('Añadir foto');
    await press('Desde tu dispositivo');
    await waitFor(() => expect(latest).toHaveLength(1));
    expect(launch).toHaveBeenCalledWith({
      mediaTypes: ['images'],
      allowsMultipleSelection: false,
      exif: false,
      quality: 0.8,
    });
    expect(latest[0]).toMatchObject({
      ref: { kind: 'device', uri: 'file:///picked.jpg' },
      mimeType: 'image/jpeg',
      byteSize: 2000,
      processingStatus: 'ready',
      moderationStatus: 'not_reviewed',
    });
  });

  it('rejects an unsupported format, an oversized file and a tiny image', async () => {
    await renderHarness([]);
    launch.mockResolvedValueOnce(pickResult(asset({ mimeType: 'image/gif' })));
    await press('Añadir foto');
    await press('Desde tu dispositivo');
    expect(await screen.findByText(/formato no es compatible/)).toBeTruthy();
    expect(screen.getByTestId('photo-manager-notice').props.accessibilityLiveRegion).toBe('polite');

    launch.mockResolvedValueOnce(pickResult(asset({ fileSize: 10 * 1024 * 1024 + 1 })));
    await press('Desde tu dispositivo');
    expect(await screen.findByText(/pesa demasiado: el máximo es 10 MB/)).toBeTruthy();

    launch.mockResolvedValueOnce(pickResult(asset({ width: 200 })));
    await press('Desde tu dispositivo');
    expect(await screen.findByText(/demasiado pequeña/)).toBeTruthy();
    expect(latest).toHaveLength(0);
  });

  it('does nothing when the picker is cancelled and reports picker errors', async () => {
    await renderHarness([]);
    launch.mockResolvedValueOnce(pickResult());
    await press('Añadir foto');
    await press('Desde tu dispositivo');
    await waitFor(() => expect(launch).toHaveBeenCalledTimes(1));
    expect(latest).toHaveLength(0);
    expect(screen.queryByTestId('photo-manager-notice')).toBeNull();

    launch.mockRejectedValueOnce(new Error('boom'));
    await press('Desde tu dispositivo');
    expect(await screen.findByText(/No se pudo abrir tus fotos/)).toBeTruthy();
  });

  it('makes primary, moves before/after, replaces and deletes with confirmation', async () => {
    launch.mockResolvedValue(pickResult(asset({ uri: 'file:///new.jpg' })));
    await renderHarness([device('a'), device('b'), device('c')]);

    await fireEvent.press(screen.getByTestId('photo-manager-slot-2'));
    await press('Hacer principal');
    expect(order()).toBe('c,a,b');

    await press('Mover después');
    expect(order()).toBe('a,c,b');
    await press('Mover antes');
    expect(order()).toBe('c,a,b');
    expect(screen.queryByRole('button', { name: 'Mover antes' })).toBeNull();

    await press('Cerrar');
    await fireEvent.press(screen.getByTestId('photo-manager-slot-1'));
    await press('Sustituir');
    await press('Desde tu dispositivo');
    await waitFor(() => expect(latest[1]?.ref).toEqual({ kind: 'device', uri: 'file:///new.jpg' }));
    expect(latest).toHaveLength(3);
    expect(latest[0]?.id).toBe('c');

    await fireEvent.press(screen.getByTestId('photo-manager-slot-0'));
    await press('Eliminar');
    expect(latest).toHaveLength(3);
    await press('Cancelar');
    expect(latest).toHaveLength(3);
    await press('Eliminar');
    await press('Sí, eliminar');
    expect(latest).toHaveLength(2);
    expect(latest.some((p) => p.id === 'c')).toBe(false);
  });

  it('opens a photo in the viewer', async () => {
    await renderHarness([device('a'), device('b')]);
    await fireEvent.press(screen.getByTestId('photo-manager-slot-0'));
    await press('Ver');
    expect(await screen.findByTestId('photo-manager-viewer')).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: 'Cerrar foto' }));
    await waitFor(() => expect(screen.queryByTestId('photo-manager-viewer')).toBeNull());
  });
});

describe('resolveMimeType', () => {
  it('normalizes jpg and deduces from extension', () => {
    expect(resolveMimeType('image/jpg', null)).toBe('image/jpeg');
    expect(resolveMimeType(undefined, 'file:///x/photo.JPG?size=1')).toBe('image/jpeg');
    expect(resolveMimeType(null, 'a.heif')).toBe('image/heic');
    expect(resolveMimeType(null, 'a.bmp')).toBe('');
  });
});

describe('PhotoGallery indicators for mapped profiles', () => {
  it.each([1, 2, 3, 6])('shows the right indicators with %i photos', async (count) => {
    const photos = Array.from({ length: count }, (_, i) => device(`p${i}`));
    await renderWithProviders(<PhotoGallery profile={photosAsProfile(photos, 'Ana')} />);
    if (count === 1) {
      expect(screen.queryByTestId('gallery-indicators')).toBeNull();
      return;
    }
    const bars = screen.getByTestId('gallery-indicators');
    expect(within(bars).getAllByTestId('gallery-bar')).toHaveLength(count - 1);
    expect(within(bars).getAllByTestId('gallery-bar-active')).toHaveLength(1);
    expect(screen.getByLabelText(`Foto 1 de ${count}`)).toBeTruthy();
  });

  it('shows the web reload note only on web', async () => {
    await renderHarness([device('a')]);
    expect(screen.queryByTestId('photo-manager-web-note')).toBeNull();
    screen.unmount();

    const os = jest.replaceProperty(Platform, 'OS', 'web');
    try {
      await renderHarness([device('a')]);
      expect(screen.getByTestId('photo-manager-web-note')).toHaveTextContent(
        /se pierden al recargar la página/,
      );
    } finally {
      os.restore();
    }
  });
});
