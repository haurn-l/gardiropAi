import type { Clothing } from '../../features/wardrobe/model/types';
import type { Outfit } from '../../features/outfits/model/outfits';

export type ServerData = {
  clothes: Clothing[];
  outfits: Outfit[];
  preferences: { name: string; styles: string[] };
};
export type Resource = keyof ServerData;
export type AppState = ServerData & {
  loaded: Record<Resource, boolean>;
  errors: Record<Resource, string | null>;
};
