import { beforeEach, expect, it, vi } from 'vitest';
import { toClothing, type ClothingResponse } from '../../wardrobe/services/clothingApi';
import { wearClothing } from '../../../shared/state/actions';
import { applyChange, getState } from '../../../shared/state/store';
import { wearOutfit } from './wearOutfit';

const request = vi.hoisted(() => vi.fn());
vi.mock('../../../shared/api/server', () => ({ api: request, apiUrl: 'http://localhost', userId: 1 }));

const shirt: ClothingResponse = {
  id: 1,
  name: 'Gömlek',
  imageUrl: null,
  color: 'Mavi',
  category: 'UST_GIYIM',
  season: 'YAZ',
  status: 'TEMIZ',
  favorite: false,
};
const pants: ClothingResponse = { ...shirt, id: 2, name: 'Pantolon', category: 'ALT_GIYIM' };
const outfit = { id: 7, createdAt: '2026-11-24', favorite: false, ratingScore: null };

beforeEach(() => {
  request.mockReset();
  applyChange('clothes', () => [toClothing(shirt), toClothing(pants)]);
  applyChange('outfits', () => []);
});

it('tek kıyafeti gövdesiz PUT ile giyer ve diğer parçayı korur', async () => {
  request.mockResolvedValue({ ...shirt, status: 'KIRLI' });
  await wearClothing('1');
  expect(request).toHaveBeenCalledExactlyOnceWith('/api/clothes/1/worn', {
    method: 'PUT',
    body: undefined,
  });
  expect(getState().clothes.map((item) => item.status)).toEqual(['KIRLI', 'TEMIZ']);
});

it('kombin için tek PUT yapar ve dönen parçaları iki listede de kullanır', async () => {
  request.mockResolvedValue({
    ...outfit,
    clothingItems: [shirt, pants].map((item) => ({ ...item, status: 'KIRLI' })),
  });
  await wearOutfit('7');
  expect(request).toHaveBeenCalledExactlyOnceWith('/api/v1/combines/7/worn', { method: 'PUT' });
  expect(getState().outfits[0].items).toEqual(getState().clothes);
  expect(getState().clothes.map((item) => item.status)).toEqual(['KIRLI', 'KIRLI']);
});

it('reddedilen kombin isteğinde sunucu hatasını iletir ve iki listeyi de korur', async () => {
  const items = [toClothing({ ...shirt, status: 'KULLANIM_DISI' }), toClothing(pants)];
  applyChange('clothes', () => items);
  applyChange('outfits', () => [{ ...outfit, id: '7', name: 'Kombin 7', rating: 0, items }]);
  const before = getState();
  request.mockRejectedValue(new Error('Kombinde kullanım dışı parça var.'));
  await expect(wearOutfit('7')).rejects.toThrow('Kombinde kullanım dışı parça var.');
  expect(request).toHaveBeenCalledTimes(1);
  expect(getState()).toBe(before);
});
