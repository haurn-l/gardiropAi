import { api, apiUrl } from '../../../shared/api/server';
import { categories, seasons, statuses, type Clothing } from '../model/types';
import type { ClothingDraft } from '../model/clothingDraft';

export type ClothingResponse = {
  id: number;
  name: string | null;
  color: string | null;
  imageUrl: string | null;
  backImageUrl?: string | null;
  deleted?: boolean;
  category: Clothing['category'];
  season: Clothing['season'];
  status: Clothing['status'];
  subCategory?: string;
  hasPrint?: boolean;
  favorite: boolean;
  userRating?: number;
  tags?: string[];
};

export function toClothing(row: ClothingResponse, origin = apiUrl): Clothing {
  if (
    !Number.isSafeInteger(row.id) ||
    row.id < 1 ||
    !Object.hasOwn(categories, row.category) ||
    !Object.hasOwn(seasons, row.season) ||
    !Object.hasOwn(statuses, row.status)
  )
    throw new Error('Sunucudan geçersiz kıyafet bilgisi geldi.');
  const tags = row.tags ?? [];
  return {
    id: String(row.id),
    name: row.deleted ? 'Silinmiş Kıyafet' : row.name || row.subCategory || categories[row.category],
    image: !row.deleted && row.imageUrl ? new URL(row.imageUrl, origin).href : '',
    ...(row.backImageUrl && !row.deleted ? { backImage: new URL(row.backImageUrl, origin).href } : {}),
    ...(row.deleted ? { deleted: true } : {}),
    color: row.color ?? '',
    category: row.category,
    season: row.season,
    status: row.status,
    subCategory: row.subCategory,
    hasPrint: row.hasPrint,
    favorite: row.favorite ?? false,
    rating: row.userRating ?? 0,
    usage: tags[0],
    tags,
  };
}

export function clothingDetails(draft: ClothingDraft, tags: string[] = []) {
  const { name, category, color, subCategory, season, hasPrint, usage } = draft;
  return {
    name,
    category,
    color,
    subCategory,
    season,
    hasPrint: !!hasPrint,
    tags: [...new Set([usage?.trim(), ...tags.slice(1)].filter((tag): tag is string => !!tag))],
  };
}

export function detailsBody(draft: ClothingDraft, tags?: string[]) {
  return JSON.stringify(clothingDetails(draft, tags));
}

export async function fetchClothes(status?: Clothing['status']) {
  const path = status ? `/api/clothes/all?status=${status}` : '/api/clothes/all';
  const rows = await api<ClothingResponse[]>(path);
  return rows.map((row) => toClothing(row));
}

export async function changeClothing(id: string, path: string, method: string, body?: string) {
  const row = await api<ClothingResponse>(`/api/clothes/${id}/${path}`, { method, body });
  return toClothing(row);
}
