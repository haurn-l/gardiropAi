import type { ClothingDraft } from '../../wardrobe/model/clothingDraft';
import type { Category, Season } from '../../wardrobe/model/types';
import type { ClothingResponse } from '../../wardrobe/services/clothingApi';

export type PhotoView = 'FRONT' | 'BACK';
export type VisionDraft = {
  draftId: string;
  revision: number;
  status: 'WAITING_VIEWS' | 'PROCESSING' | 'READY' | 'FAILED' | 'CANCELLED' | 'SAVED';
  category: Category;
  expiresAt?: string | null;
  views: Partial<Record<PhotoView, string>>;
  frontImageUrl?: string | null;
  backImageUrl?: string | null;
  suggestions?: {
    subCategory?: string | null;
    color?: string | null;
    season?: Season | null;
    hasPrint?: boolean | null;
  } | null;
  error?: { code: string; stage: string; message: string; retryable: boolean } | null;
  clothingItemId?: number | null;
};

export type VisionUpload = { image: string; captureId: string; view: PhotoView; revision: number };
export type VisionCapture = {
  draftId?: string;
  latest?: VisionDraft;
  upload?: VisionUpload;
  pending?: Promise<VisionDraft>;
  confirming?: Promise<ClothingResponse>;
  backSubmitted?: boolean;
  confirmed?: boolean;
};

export function applyVisionSuggestions(original: ClothingDraft, draft: VisionDraft): ClothingDraft {
  const suggested = draft.suggestions;
  return {
    ...original,
    subCategory: suggested?.subCategory ?? original.subCategory,
    color: suggested?.color ?? original.color,
    season: suggested?.season ?? original.season,
    hasPrint: suggested?.hasPrint ?? original.hasPrint,
  };
}
