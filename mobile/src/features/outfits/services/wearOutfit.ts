import { receivedOutfit } from '../../../shared/state/collection';
import { applyChange } from '../../../shared/state/store';
import { markOutfitWorn } from './outfitApi';

export async function wearOutfit(id: string) {
  // Sunucu tüm kombini tek işlemde doğrular. Bir parça kullanım dışıysa iki liste de korunur.
  const outfit = await markOutfitWorn(id);
  const worn = new Map(outfit.items.filter((item) => !item.deleted).map((item) => [item.id, item]));
  applyChange('clothes', (clothes) => clothes.map((item) => worn.get(item.id) ?? item));
  return receivedOutfit(outfit);
}
