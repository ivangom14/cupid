import { Platform, StyleSheet } from 'react-native';
import { fireEvent, screen, waitFor, within } from '@testing-library/react-native';
import * as ImagePicker from 'expo-image-picker';
import { useState } from 'react';

import { PhotoGallery } from '@/components';
import type { MyPhoto } from '@/domain';
import { defaultCrop } from '@/domain/profile';
import { renderWithProviders } from '@/test/utils';

import { PhotoManager } from './PhotoManager';
import { photosAsProfile } from './photoProfile';
import { resolveMimeType } from './photoSources';

jest.mock('expo-image-picker', () => ({
  launchImageLibraryAsync: jest.fn(),
  launchCameraAsync: jest.fn(),
  requestCameraPermissionsAsync: jest.fn(),
}));
const launch = jest.mocked(ImagePicker.launchImageLibraryAsync);
const camera = jest.mocked(ImagePicker.launchCameraAsync);
const cameraPermission = jest.mocked(ImagePicker.requestCameraPermissionsAsync);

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
  camera.mockReset();
  cameraPermission.mockReset();
  latest = [];
});

const withWeb = async (fn: () => Promise<void>) => {
  const os = jest.replaceProperty(Platform, 'OS', 'web');
  try {
    await fn();
  } finally {
    os.restore();
  }
};
const openMenu = async (index: number) => {
  await fireEvent.press(await screen.findByTestId(`photo-manager-more-${index}`));
};
const menuAction = async (name: string) =>
  await fireEvent.press(await screen.findByTestId(`photo-manager-action-${name}`));
const savedCrop = () => latest.map((p) => p.crop);

describe('PhotoManager', () => {
  it('shows count, privacy note, main badge, discreet empty cards and no add block', async () => {
    await renderHarness([device('a'), device('b')]);
    expect(screen.getByText('2 de 6')).toBeTruthy();
    expect(screen.getByText('Tus fotos se quedan en este dispositivo (demo)')).toBeTruthy();
    expect(screen.getByText('Principal')).toBeTruthy();
    expect(screen.getAllByRole('button', { name: /Hueco libre/ })).toHaveLength(4);
    expect(screen.getAllByText('Añadir')).toHaveLength(4);
    expect(screen.queryByRole('button', { name: 'Añadir foto' })).toBeNull();
    expect(screen.queryByTestId('photo-manager-actions')).toBeNull();
    expect(screen.getByRole('button', { name: 'Opciones de la foto 2' })).toBeTruthy();
  });

  describe('web: the empty card opens the browser picker directly', () => {
    it('calls the picker synchronously in onPress, with no own menu', async () => {
      await withWeb(async () => {
        launch.mockReturnValue(new Promise(() => undefined)); // selector abierto
        await renderHarness([]);
        await fireEvent.press(screen.getByTestId('photo-manager-slot-0'));
        expect(launch).toHaveBeenCalledTimes(1); // sin esperar a nada
        expect(screen.queryByTestId('photo-manager-overlay')).toBeNull();
        expect(screen.queryByText('Fototeca')).toBeNull();
        expect(cameraPermission).not.toHaveBeenCalled();
      });
    });

    it('cancelling the picker changes nothing', async () => {
      await withWeb(async () => {
        launch.mockResolvedValueOnce(pickResult());
        await renderHarness([device('a')]);
        await fireEvent.press(screen.getByTestId('photo-manager-slot-1'));
        await waitFor(() => expect(launch).toHaveBeenCalledTimes(1));
        expect(screen.queryByTestId('crop-editor')).toBeNull();
        expect(screen.queryByTestId('photo-manager-notice')).toBeNull();
        expect(latest).toHaveLength(1);
      });
    });

    it('opens the crop editor after picking; cancelling it adds nothing; saving adds the photo with crop', async () => {
      await withWeb(async () => {
        launch.mockResolvedValue(pickResult(asset({ width: 2000, height: 1000 })));
        await renderHarness([]);
        await fireEvent.press(screen.getByTestId('photo-manager-slot-0'));
        expect(await screen.findByTestId('crop-editor')).toBeTruthy();
        expect(screen.getByTestId('crop-editor-frame')).toBeTruthy();
        expect(latest).toHaveLength(0);

        await fireEvent.press(screen.getByTestId('crop-editor-cancel'));
        await waitFor(() => expect(screen.queryByTestId('crop-editor')).toBeNull());
        expect(latest).toHaveLength(0);

        await fireEvent.press(screen.getByTestId('photo-manager-slot-0'));
        await screen.findByTestId('crop-editor');
        await fireEvent.press(screen.getByTestId('crop-editor-zoom-in'));
        await fireEvent.press(screen.getByTestId('crop-editor-save'));
        await waitFor(() => expect(latest).toHaveLength(1));
        const crop = latest[0]?.crop;
        expect(latest[0]).toMatchObject({
          ref: { kind: 'device', uri: 'file:///picked.jpg' },
          mimeType: 'image/jpeg',
          processingStatus: 'ready',
        });
        expect(crop).toBeDefined();
        // La foto horizontal con zoom ×1.25: el rectángulo es menor que el máximo 4:5.
        const base = defaultCrop(2000, 1000);
        expect(crop!.width).toBeCloseTo(base.width / 1.25, 6);
        expect((crop!.width * 2000) / (crop!.height * 1000)).toBeCloseTo(0.8, 6);
        expect(screen.getByText('Foto añadida. Ahora tienes 1 de 6.')).toBeTruthy();
        expect(screen.queryByTestId('crop-editor')).toBeNull();
      });
    });

    it('replaces through the editor: cancel keeps the photo, save swaps it', async () => {
      await withWeb(async () => {
        launch.mockResolvedValue(pickResult(asset({ uri: 'file:///new.jpg' })));
        await renderHarness([device('a'), device('b')]);
        await openMenu(1);
        await menuAction('replace');
        await screen.findByTestId('crop-editor');
        await fireEvent.press(screen.getByTestId('crop-editor-cancel'));
        await waitFor(() => expect(screen.queryByTestId('crop-editor')).toBeNull());
        expect(order()).toBe('a,b');

        await openMenu(1);
        await menuAction('replace');
        await screen.findByTestId('crop-editor');
        await fireEvent.press(screen.getByTestId('crop-editor-save'));
        await waitFor(() =>
          expect(latest[1]?.ref).toEqual({ kind: 'device', uri: 'file:///new.jpg' }),
        );
        expect(latest[1]?.crop).toBeDefined();
        expect(latest).toHaveLength(2);
        expect(screen.getByText('Foto 2 sustituida.')).toBeTruthy();
      });
    });
  });

  describe('native: compact sheet with Fototeca / Hacer foto', () => {
    it('opens the sheet first and then the library, then the editor', async () => {
      launch.mockResolvedValue(pickResult(asset()));
      await renderHarness([]);
      await fireEvent.press(screen.getByTestId('photo-manager-slot-0'));
      expect(launch).not.toHaveBeenCalled();
      expect(await screen.findByText('Fototeca')).toBeTruthy();
      expect(screen.getByText('Hacer foto')).toBeTruthy();
      await fireEvent.press(screen.getByTestId('photo-manager-source-library'));
      expect(await screen.findByTestId('crop-editor')).toBeTruthy();
      expect(launch).toHaveBeenCalledWith({
        mediaTypes: ['images'],
        allowsMultipleSelection: false,
        exif: false,
        quality: 0.8,
      });
      await fireEvent.press(screen.getByTestId('crop-editor-save'));
      await waitFor(() => expect(latest).toHaveLength(1));
    });

    it('takes a photo with the camera when permission is granted', async () => {
      cameraPermission.mockResolvedValue({ granted: true } as ImagePicker.PermissionResponse);
      camera.mockResolvedValue(pickResult(asset({ uri: 'file:///cam.jpg' })));
      await renderHarness([]);
      await fireEvent.press(screen.getByTestId('photo-manager-slot-0'));
      await fireEvent.press(await screen.findByTestId('photo-manager-source-camera'));
      await screen.findByTestId('crop-editor');
      await fireEvent.press(screen.getByTestId('crop-editor-save'));
      await waitFor(() =>
        expect(latest[0]?.ref).toEqual({ kind: 'device', uri: 'file:///cam.jpg' }),
      );
    });

    it('explains a denied camera permission and offers the library again', async () => {
      cameraPermission.mockResolvedValue({ granted: false } as ImagePicker.PermissionResponse);
      await renderHarness([]);
      await fireEvent.press(screen.getByTestId('photo-manager-slot-0'));
      await fireEvent.press(await screen.findByTestId('photo-manager-source-camera'));
      expect(await screen.findByText(/No tenemos permiso para usar la cámara/)).toBeTruthy();
      expect(screen.getByTestId('photo-manager-source-library')).toBeTruthy();
      expect(camera).not.toHaveBeenCalled();
      expect(latest).toHaveLength(0);
    });

    it('cancelling the picker changes nothing and picker errors are reported', async () => {
      launch.mockResolvedValueOnce(pickResult());
      await renderHarness([]);
      await fireEvent.press(screen.getByTestId('photo-manager-slot-0'));
      await fireEvent.press(await screen.findByTestId('photo-manager-source-library'));
      await waitFor(() => expect(launch).toHaveBeenCalledTimes(1));
      expect(screen.queryByTestId('crop-editor')).toBeNull();
      expect(screen.queryByTestId('photo-manager-notice')).toBeNull();
      expect(latest).toHaveLength(0);

      launch.mockRejectedValueOnce(new Error('boom'));
      await fireEvent.press(screen.getByTestId('photo-manager-slot-0'));
      await fireEvent.press(await screen.findByTestId('photo-manager-source-library'));
      expect(await screen.findByText(/No se pudo abrir tus fotos/)).toBeTruthy();
    });
  });

  it('rejects an unsupported format, an oversized file and a tiny image (no editor)', async () => {
    await withWeb(async () => {
      await renderHarness([]);
      launch.mockResolvedValueOnce(pickResult(asset({ mimeType: 'image/gif' })));
      await fireEvent.press(screen.getByTestId('photo-manager-slot-0'));
      expect(await screen.findByText(/formato no es compatible/)).toBeTruthy();
      expect(screen.getByTestId('photo-manager-notice').props.accessibilityLiveRegion).toBe(
        'polite',
      );

      launch.mockResolvedValueOnce(pickResult(asset({ fileSize: 10 * 1024 * 1024 + 1 })));
      await fireEvent.press(screen.getByTestId('photo-manager-slot-0'));
      expect(await screen.findByText(/pesa demasiado: el máximo es 10 MB/)).toBeTruthy();

      launch.mockResolvedValueOnce(pickResult(asset({ width: 200 })));
      await fireEvent.press(screen.getByTestId('photo-manager-slot-0'));
      expect(await screen.findByText(/demasiado pequeña/)).toBeTruthy();
      expect(screen.queryByTestId('crop-editor')).toBeNull();
      expect(latest).toHaveLength(0);
    });
  });

  describe('«⋯» menu', () => {
    it('offers «Establecer como principal» only when it is not the first photo', async () => {
      await renderHarness([device('a'), device('b'), device('c')]);
      await openMenu(0);
      expect(screen.queryByTestId('photo-manager-action-primary')).toBeNull();
      expect(screen.queryByTestId('photo-manager-action-before')).toBeNull();
      expect(screen.getByText('Ver fotografía')).toBeTruthy();
      expect(screen.getByText('Ajustar encuadre')).toBeTruthy();
      expect(screen.getByText('Mover después')).toBeTruthy();
      await fireEvent.press(screen.getByTestId('photo-manager-panel-close'));
      await waitFor(() => expect(screen.queryByTestId('photo-manager-actions')).toBeNull());

      await openMenu(2);
      expect(screen.getByText('Establecer como principal')).toBeTruthy();
      expect(screen.queryByTestId('photo-manager-action-after')).toBeNull();
    });

    it('changes the main photo, moves before/after and deletes with confirmation', async () => {
      await renderHarness([device('a'), device('b'), device('c')]);
      await openMenu(2);
      await menuAction('primary');
      expect(order()).toBe('c,a,b');
      expect(screen.getByText('Ahora es tu foto principal.')).toBeTruthy();

      await openMenu(0);
      await menuAction('after');
      expect(order()).toBe('a,c,b');
      await openMenu(1);
      await menuAction('before');
      expect(order()).toBe('c,a,b');

      await openMenu(0);
      await menuAction('delete');
      expect(latest).toHaveLength(3); // pide confirmación
      await fireEvent.press(screen.getByTestId('photo-manager-delete-cancel'));
      expect(latest).toHaveLength(3);
      await menuAction('delete');
      await fireEvent.press(screen.getByTestId('photo-manager-delete-confirm'));
      expect(order()).toBe('a,b');
      expect(screen.getByText('Foto eliminada. Ahora tienes 2 de 6.')).toBeTruthy();
    });

    it('opens a photo in the viewer from the menu and from the card', async () => {
      await renderHarness([device('a'), device('b')]);
      await openMenu(0);
      await menuAction('view');
      expect(await screen.findByTestId('photo-manager-viewer')).toBeTruthy();
      await fireEvent.press(screen.getByRole('button', { name: 'Cerrar foto' }));
      await waitFor(() => expect(screen.queryByTestId('photo-manager-viewer')).toBeNull());
      await fireEvent.press(screen.getByTestId('photo-manager-slot-1'));
      expect(await screen.findByTestId('photo-manager-viewer')).toBeTruthy();
    });

    it('re-opens the editor with the current crop and keeps it when saving untouched', async () => {
      const crop = { x: 0.1, y: 0.15, width: 0.4, height: (0.4 * 800) / 0.8 / 1000 };
      await renderHarness([{ ...device('a'), crop }, device('b')]);
      await openMenu(0);
      await menuAction('adjust');
      expect(await screen.findByTestId('crop-editor')).toBeTruthy();
      await fireEvent.press(screen.getByTestId('crop-editor-save'));
      await waitFor(() => expect(screen.queryByTestId('crop-editor')).toBeNull());
      const saved = latest[0]!.crop!;
      for (const k of ['x', 'y', 'width', 'height'] as const) {
        expect(Math.abs(saved[k] - crop[k])).toBeLessThan(1e-6);
      }
      expect(screen.getByText('Encuadre actualizado.')).toBeTruthy();

      // Cancelar no cambia nada; Restablecer vuelve al encuadre por defecto.
      await openMenu(0);
      await menuAction('adjust');
      await fireEvent.press(await screen.findByTestId('crop-editor-reset'));
      await fireEvent.press(screen.getByTestId('crop-editor-save'));
      await waitFor(() => expect(screen.queryByTestId('crop-editor')).toBeNull());
      const def = defaultCrop(800, 1000);
      expect(latest[0]!.crop!.width).toBeCloseTo(def.width, 6);
      expect(latest[1]!.crop).toBeUndefined();

      await openMenu(1);
      await menuAction('adjust');
      await fireEvent.press(await screen.findByTestId('crop-editor-cancel'));
      await waitFor(() => expect(screen.queryByTestId('crop-editor')).toBeNull());
      expect(savedCrop()[1]).toBeUndefined();
    });
  });

  describe('demo sample photos', () => {
    const original = process.env.EXPO_PUBLIC_DATA_SOURCE;
    afterEach(() => {
      if (original === undefined) delete process.env.EXPO_PUBLIC_DATA_SOURCE;
      else process.env.EXPO_PUBLIC_DATA_SOURCE = original;
    });

    it('adds a sample with its default crop, without opening the editor', async () => {
      await renderHarness([]);
      expect(screen.getByText('Usar fotos de prueba (demo)')).toBeTruthy();
      await fireEvent.press(screen.getByTestId('photo-manager-demo-samples'));
      expect(await screen.findByText(/no de personas reales/)).toBeTruthy();
      await fireEvent.press(await screen.findByTestId('photo-manager-sample-0'));
      expect(latest).toHaveLength(1);
      expect(latest[0]?.ref.kind).toBe('sample');
      expect(latest[0]?.crop).toEqual(
        defaultCrop(latest[0]!.width, latest[0]!.height, latest[0]!.focus),
      );
      expect(screen.queryByTestId('crop-editor')).toBeNull();
      expect(screen.getByText('Foto añadida. Ahora tienes 1 de 6.')).toBeTruthy();

      await fireEvent.press(screen.getByTestId('photo-manager-demo-samples'));
      await screen.findByTestId('photo-manager-samples');
      expect(
        screen.getByRole('button', { name: 'Foto de prueba 1, ficticia, ya añadida' }),
      ).toBeDisabled();
    });

    it('offers samples in the native sheet too', async () => {
      await renderHarness([]);
      await fireEvent.press(screen.getByTestId('photo-manager-slot-0'));
      expect(await screen.findByText('Fotos de prueba (demo)')).toBeTruthy();
    });

    it('never offers sample photos when the data source is the API', async () => {
      process.env.EXPO_PUBLIC_DATA_SOURCE = 'api';
      await renderHarness([]);
      expect(screen.queryByText('Usar fotos de prueba (demo)')).toBeNull();
      expect(screen.queryByTestId('photo-manager-demo-samples')).toBeNull();
      await fireEvent.press(screen.getByTestId('photo-manager-slot-0'));
      expect(await screen.findByText('Fototeca')).toBeTruthy();
      expect(screen.queryByText('Fotos de prueba (demo)')).toBeNull();
    });
  });

  it('does not exceed the maximum of photos', async () => {
    await renderHarness([device('a'), device('b')], 2);
    expect(screen.queryByRole('button', { name: /Hueco libre/ })).toBeNull();
    expect(screen.getByText('Has llegado al máximo de 2 fotos.')).toBeTruthy();
    expect(screen.queryByTestId('photo-manager-demo-samples')).toBeNull();
    expect(latest).toHaveLength(2);
  });

  it('renders six cards by default and respects the limit of 6', async () => {
    await renderHarness(Array.from({ length: 6 }, (_, i) => device(`p${i}`)));
    expect(screen.getByText('6 de 6')).toBeTruthy();
    expect(screen.getAllByRole('button', { name: /Opciones de la foto/ })).toHaveLength(6);
    expect(screen.queryByRole('button', { name: /Hueco libre/ })).toBeNull();
  });

  it('sizes every card explicitly at 4:5 once the grid is measured (not flattened on native)', async () => {
    await renderHarness([device('a')]);
    const empty = () => screen.getByRole('button', { name: 'Hueco libre 2: añadir foto' });
    // 3 columnas en 342 px con 2 huecos de spacing.sm: celdas de ancho entero y alto = ancho / 0,8.
    fireEvent(screen.getByTestId('photo-manager-grid'), 'layout', {
      nativeEvent: { layout: { width: 342, height: 0, x: 0, y: 0 } },
    });
    await waitFor(() => {
      const style = StyleSheet.flatten(empty().props.style) as { width: number; height: number };
      expect(style.width).toBe(108);
      expect(style.height).toBe(135);
    });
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
