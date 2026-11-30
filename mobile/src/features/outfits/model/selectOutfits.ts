import type { Outfit } from './outfits';
import { parseOutfitTimestamp } from './outfitDate';

export type OutfitSort = 'newest' | 'oldest' | 'rating';
type SortableOutfit = Pick<Outfit, 'id' | 'createdAt'> & { rating: number | null };

function compareId(a: SortableOutfit, b: SortableOutfit): number {
  if (a.id === b.id) {
    return 0;
  }
  return a.id < b.id ? -1 : 1;
}

function compareDate(
  a: SortableOutfit,
  b: SortableOutfit,
  direction: 'newest' | 'oldest'
): number {
  const timeA = parseOutfitTimestamp(a.createdAt);
  const timeB = parseOutfitTimestamp(b.createdAt);

  if (timeA === null && timeB === null) {
    return compareId(a, b);
  }
  if (timeA === null) {
    return 1;
  }
  if (timeB === null) {
    return -1;
  }
  if (timeA === timeB) {
    return compareId(a, b);
  }
  return direction === 'newest' ? timeB - timeA : timeA - timeB;
}

function compareByRating(a: SortableOutfit, b: SortableOutfit): number {
  if (!a.rating && !b.rating) {
    return compareDate(a, b, 'newest');
  }
  if (!a.rating) {
    return 1;
  }
  if (!b.rating) {
    return -1;
  }
  if (a.rating !== b.rating) {
    return b.rating - a.rating;
  }
  return compareDate(a, b, 'newest');
}

/**
 * Kombin listesini seçilen sıraya göre yeni bir dizi olarak döndürür.
 * Girdi dizisini değiştirmez; geçersiz tarihli ve puansız kayıtları ilgili sıranın sonuna taşır.
 */
export function selectOutfits<T extends SortableOutfit>(
  items: readonly T[],
  sort: OutfitSort
): T[] {
  const copy = [...items];

  copy.sort((a, b) => {
    if (sort === 'oldest') {
      return compareDate(a, b, 'oldest');
    }
    if (sort === 'rating') {
      return compareByRating(a, b);
    }
    return compareDate(a, b, 'newest');
  });

  return copy;
}
