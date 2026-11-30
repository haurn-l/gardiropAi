import type { Clothing } from '../../features/wardrobe/model/types';
import type { Outfit } from '../../features/outfits/model/outfits';
import { applyChange } from './store';

function upsert<T extends { id: string }>(items: T[], item: T) {
  if (!items.some((entry) => entry.id === item.id)) return [item, ...items];
  return items.map((entry) => (entry.id === item.id ? item : entry));
}

export function receivedClothing(item: Clothing) {
  applyChange('clothes', (items) => upsert(items, item));
  return item;
}
export function receivedOutfit(outfit: Outfit) {
  applyChange('outfits', (items) => upsert(items, outfit));
  return outfit;
}
