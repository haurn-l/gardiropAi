import type { Clothing } from './types';

export type ClothingDraft = Pick<
  Clothing,
  'name' | 'color' | 'category' | 'season' | 'subCategory' | 'hasPrint' | 'usage'
>;

export const blankDraft: ClothingDraft = {
  name: '',
  color: '',
  category: 'UST_GIYIM',
  season: 'HER_MEVSIM',
};
