import { File } from 'expo-file-system';
import { api } from '../../../shared/api/server';
import type { ClothingDraft } from '../../wardrobe/model/clothingDraft';
import { clothingDetails, type ClothingResponse } from '../../wardrobe/services/clothingApi';
import type { VisionDraft, VisionUpload } from '../model/visionDraft';

const base = '/api/clothes/vision-drafts';

export function uploadVisionView(draftId: string, category: ClothingDraft['category'], upload: VisionUpload) {
  const body = new FormData();
  body.append('photo', new File(upload.image));
  if (upload.view === 'FRONT') {
    body.append('draftId', draftId);
    body.append('category', category);
    return api<VisionDraft>(`${base}/start`, { method: 'POST', body });
  }

  body.append('captureId', upload.captureId);
  body.append('revision', String(upload.revision));
  return api<VisionDraft>(`${base}/${draftId}/views/BACK`, { method: 'PUT', body });
}

export function fetchVisionDraft(draftId: string, signal?: AbortSignal) {
  // READY yanıtı görsel meta verisini almak için model servisine bir kez daha gider.
  return api<VisionDraft>(`${base}/${draftId}`, { signal, timeoutMs: 36000 });
}

export function confirmVisionDraft(draftId: string, revision: number, details: ClothingDraft) {
  return api<ClothingResponse>(`${base}/${draftId}/confirm`, {
    method: 'POST', body: JSON.stringify({ revision, details: clothingDetails(details) }), timeoutMs: 85000,
  });
}

export function discardVisionDraft(draftId: string, revision: number) {
  return api<void>(`${base}/${draftId}?revision=${revision}`, { method: 'DELETE', timeoutMs: 20000 });
}
