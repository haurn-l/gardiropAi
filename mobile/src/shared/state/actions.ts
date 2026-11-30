import { api } from '../api/server';
import { applyChange } from './store';
import { receivedClothing } from './collection';
import { changeClothing, detailsBody } from '../../features/wardrobe/services/clothingApi';
import type { Clothing, ItemStatus } from '../../features/wardrobe/model/types';
import type { ClothingDraft } from '../../features/wardrobe/model/clothingDraft';

export function editClothing(item: Clothing, draft: ClothingDraft) {
  return changeClothing(item.id, 'details', 'PUT', detailsBody(draft, item.tags)).then(receivedClothing);
}
export function setClothingStatus(id: string, status: ItemStatus) {
  return changeClothing(id, `status?status=${status}`, 'PUT').then(receivedClothing);
}
export function wearClothing(id: string) {
  return changeClothing(id, 'worn', 'PUT').then(receivedClothing);
}
export function rateClothing(id: string, score: number) {
  const request = score
    ? changeClothing(id, `rate?ratingScore=${score}`, 'PATCH')
    : changeClothing(id, 'rate', 'DELETE');
  return request.then(receivedClothing);
}
export function setFavorite(item: Clothing) {
  return changeClothing(item.id, `favorite?favorite=${!item.favorite}`, 'PUT').then(receivedClothing);
}
export async function removeClothing(id: string) {
  await api<void>(`/api/clothes/${id}`, { method: 'DELETE' });
  applyChange('clothes', (items) => items.filter((item) => item.id !== id));
}
