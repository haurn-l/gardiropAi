import { receivedOutfit } from '../../../shared/state/collection';
import { applyChange } from '../../../shared/state/store';
import * as api from './outfitApi';

export function createOutfit(ids: string[]) {
  return api.createOutfit(ids).then(receivedOutfit);
}
export function changeOutfit(id: string, patch: { favorite: boolean } | { rating: number }) {
  return api.changeOutfit(id, patch).then(receivedOutfit);
}
export async function deleteOutfit(id: string) {
  await api.deleteOutfit(id);
  applyChange('outfits', (items) => items.filter((item) => item.id !== id));
}
