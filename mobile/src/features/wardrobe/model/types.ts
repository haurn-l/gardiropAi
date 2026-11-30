export type Category = 'UST_GIYIM' | 'ALT_GIYIM' | 'DIS_GIYIM' | 'AYAKKABI' | 'AKSESUAR' | 'EKIPMAN';
export type Season = 'KIS' | 'YAZ' | 'SONBAHAR' | 'ILKBAHAR' | 'HER_MEVSIM';
export type ItemStatus = 'TEMIZ' | 'KIRLI' | 'KULLANIM_DISI';

export type Clothing = {
  id: string;
  name: string;
  image: string;
  backImage?: string;
  deleted?: boolean;
  category: Category;
  color: string;
  season: Season;
  status: ItemStatus;
  favorite: boolean;
  rating: number;
  tags?: string[];
  subCategory?: string;
  hasPrint?: boolean;
  usage?: string;
};
export const categories: Record<Category, string> = {
  UST_GIYIM: 'Üst giyim',
  ALT_GIYIM: 'Alt giyim',
  DIS_GIYIM: 'Dış giyim',
  AYAKKABI: 'Ayakkabı',
  AKSESUAR: 'Aksesuar',
  EKIPMAN: 'Ekipman',
};
export const seasons: Record<Season, string> = {
  KIS: 'Kış',
  YAZ: 'Yaz',
  SONBAHAR: 'Sonbahar',
  ILKBAHAR: 'İlkbahar',
  HER_MEVSIM: 'Her mevsim',
};
export const statuses: Record<ItemStatus, string> = {
  TEMIZ: 'Temiz',
  KIRLI: 'Kirli',
  KULLANIM_DISI: 'Kullanım dışı',
};
