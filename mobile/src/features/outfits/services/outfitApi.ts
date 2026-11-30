import { api, userId } from '../../../shared/api/server';
import { toClothing, type ClothingResponse } from '../../wardrobe/services/clothingApi';
import type { Outfit } from '../model/outfits';

type CombineResponse = {
  id: number;
  createdAt: string;
  favorite: boolean;
  ratingScore: number | null;
  clothingItems: ClothingResponse[];
};
const path = '/api/v1/combines';
function toOutfit(row: CombineResponse): Outfit {
  return {
    id: String(row.id),
    name: `Kombin ${row.id}`,
    createdAt: row.createdAt,
    items: row.clothingItems.map((item) => toClothing(item)),
    rating: row.ratingScore ?? 0,
    favorite: row.favorite,
  };
}
export async function fetchOutfits() {
  return (await api<CombineResponse[]>(`${path}/user/${userId}`)).map(toOutfit);
}
export async function createOutfit(ids: string[]) {
  return toOutfit(
    await api<CombineResponse>(path, {
      method: 'POST',
      body: JSON.stringify({ userId, clothingItemIds: ids.map(Number) }),
    }),
  );
}
export function changeOutfit(id: string, patch: { favorite: boolean } | { rating: number }) {
  const favorite = 'favorite' in patch;
  const field = favorite ? `favorite?favorite=${patch.favorite}` : `rate?ratingScore=${patch.rating}`;
  return api<CombineResponse>(`${path}/${id}/${field}`, { method: favorite ? 'PUT' : 'PATCH' }).then(
    toOutfit,
  );
}
export function deleteOutfit(id: string) {
  return api<void>(`${path}/${id}`, { method: 'DELETE' });
}
export function markOutfitWorn(id: string) {
  return api<CombineResponse>(`${path}/${id}/worn`, { method: 'PUT' }).then(toOutfit);
}
