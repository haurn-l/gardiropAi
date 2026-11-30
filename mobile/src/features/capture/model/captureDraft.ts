import type { ClothingDraft } from '../../wardrobe/model/clothingDraft';
import type { ClothingResponse } from '../../wardrobe/services/clothingApi';

import type { VisionCapture } from './visionDraft';

export type CaptureMode = 'single' | 'vision';

// Yalnızca açık ekleme akışına aittir. Kamera geri dönüşünde seçimler korunur.
export type Capture = {
  details: ClothingDraft;
  image?: string;
  vision?: VisionCapture;
  uploadId?: string;
  confirmed?: boolean;
  pending?: Promise<ClothingResponse>;
};
let current: Capture | undefined;
export const getCapture = () => current;
export function startCapture(details: ClothingDraft, mode: CaptureMode = 'single') {
  current = mode === 'vision' ? { details, vision: {} } : { details };
}
export function takePhoto(image: string) {
  if (current && !current.vision) current = { details: current.details, image };
}
export function clearCapture() {
  current = undefined;
}
