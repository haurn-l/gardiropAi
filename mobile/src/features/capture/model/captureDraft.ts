import type { ClothingDraft } from '../../wardrobe/model/clothingDraft';
import type { ClothingResponse } from '../../wardrobe/services/clothingApi';

// Yalnızca açık ekleme akışına aittir. Kamera geri dönüşünde seçimler korunur.
export type Capture = {
  details: ClothingDraft;
  image?: string;
  uploadId?: string;
  confirmed?: boolean;
  pending?: Promise<ClothingResponse>;
};
let current: Capture | undefined;
export const getCapture = () => current;
export function startCapture(details: ClothingDraft) {
  current = { details };
}
export function takePhoto(image: string) {
  if (current) current = { details: current.details, image };
}
export function clearCapture() {
  current = undefined;
}
