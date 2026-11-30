import { beforeEach, expect, it, vi } from 'vitest';
import { makeItem } from '../../test/fixtures';

const backend = vi.hoisted(() => ({ clothes: vi.fn(), outfits: vi.fn(), profile: vi.fn() }));
vi.mock('../../features/wardrobe/services/clothingApi', () => ({ fetchClothes: backend.clothes }));
vi.mock('../../features/outfits/services/outfitApi', () => ({ fetchOutfits: backend.outfits }));
vi.mock('../../features/profile/services/profileApi', () => ({ fetchProfile: backend.profile }));
beforeEach(() => {
  vi.resetModules();
  vi.resetAllMocks();
  backend.clothes.mockResolvedValue([]);
  backend.outfits.mockResolvedValue([]);
  backend.profile.mockResolvedValue({ name: 'Mobil', styles: [] });
});

it('gardırop hatasını diğer ekranların verisinden ayrı tutar', async () => {
  backend.clothes.mockRejectedValue(new Error('Bağlantı kesildi.'));
  const { getState, refresh } = await import('./store');
  await Promise.all([refresh('clothes'), refresh('preferences')]);
  expect(getState()).toMatchObject({
    clothes: [],
    errors: { clothes: 'Bağlantı kesildi.', preferences: null },
  });
});

it('açık ekranı yükler ve profil ekranına dönünce mevcut profili kullanır', async () => {
  const { refresh } = await import('./store');
  const { openScreen, screenResource } = await import('./screenData');
  await refresh('preferences');
  openScreen(screenResource('/profile'));
  openScreen(screenResource('/'));
  await refresh('clothes');
  expect(backend.clothes).toHaveBeenCalledTimes(1);
  expect(backend.outfits).not.toHaveBeenCalled();
  expect(backend.profile).toHaveBeenCalledTimes(1);
  openScreen(screenResource('/outfits'));
  await refresh('outfits');
  expect(backend.outfits).toHaveBeenCalledTimes(1);
  expect(screenResource('/capture')).toBeUndefined();
});

it('yazma öncesi başlayan okuma güncel kaydı ezemez', async () => {
  let finish!: (items: unknown[]) => void;
  const saved = makeItem({ id: '12' });
  backend.clothes.mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        finish = resolve;
      }),
  );
  backend.clothes.mockResolvedValueOnce([saved]);
  const { getState, refresh, applyChange } = await import('./store');
  const previous = refresh('clothes');
  await Promise.resolve();
  applyChange('clothes', () => [saved]);
  await refresh('clothes');
  finish([]);
  await previous;
  expect(getState().clothes).toEqual([saved]);
  expect(backend.outfits).not.toHaveBeenCalled();
  expect(backend.profile).not.toHaveBeenCalled();
});
