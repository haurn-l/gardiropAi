import type { Clothing } from '../../wardrobe/model/types';

export type Outfit = {
  id: string;
  name: string;
  items: Clothing[];
  createdAt: string;
  rating: number;
  favorite: boolean;
};
