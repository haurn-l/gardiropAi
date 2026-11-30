import type { Clothing } from '../features/wardrobe/model/types';

export function makeItem(extra: Partial<Clothing> = {}): Clothing {
  return {
    id: 'shirt',
    name: 'Gömlek',
    color: 'Kırmızı',
    category: 'UST_GIYIM',
    season: 'YAZ',
    image: '',
    favorite: false,
    rating: 0,
    status: 'TEMIZ',
    ...extra,
  };
}
