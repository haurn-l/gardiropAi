import { describe, it, expect } from 'vitest';
import { toClothing, detailsBody, type ClothingResponse } from './clothingApi';
import { normalizeApiUrl } from '../../../shared/api/client';

const row: ClothingResponse = {
  id: 12,
  imageUrl: '/api/clothes/photos/abc',
  name: null,
  subCategory: 'Tişört',
  category: 'UST_GIYIM',
  season: 'YAZ',
  status: 'TEMIZ',
  color: 'Krem',
  favorite: true,
  tags: ['Günlük', 'keten'],
  userRating: 4,
};
describe('gardırop sunucu sözleşmesi', () => {
  it('sunucudaki fotoğraf ve parça kimliğini kullanır', () => {
    const item = toClothing(row, 'http://localhost:8080');
    expect(item).toMatchObject({
      name: 'Tişört',
      id: '12',
      image: 'http://localhost:8080/api/clothes/photos/abc',
      rating: 4,
    });
    expect(JSON.parse(detailsBody({ ...item, usage: 'Ofis' }, item.tags)).tags).toEqual([
      'Ofis',
      'keten',
    ]);
  });
  it('geçersiz kimliği reddeder', () => {
    expect(() => toClothing({ ...row, id: 0 })).toThrow();
  });
  it('sunucu adresinde parola kabul etmez', () => {
    expect(() => normalizeApiUrl('https://user:pass@example.com')).toThrow();
  });
});
