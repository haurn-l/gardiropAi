import { uuid } from 'expo';
import { ApiError, canRetryRequest } from '../../../shared/api/client';
import type { ClothingDraft } from '../../wardrobe/model/clothingDraft';
import type { Capture } from '../model/captureDraft';
import type { VisionCapture } from '../model/visionDraft';
import { confirmVisionDraft, discardVisionDraft, fetchVisionDraft, uploadVisionView } from './visionApi';

export async function sendVisionPhoto(capture: Capture, image?: string) {
  const vision = capture.vision;
  if (!vision || vision.backSubmitted) throw new Error('Bu fotoğraf taslağı zaten incelemede.');
  if (vision.pending) return vision.pending;

  vision.draftId ??= uuid.v4();
  const draftId = vision.draftId;
  if (!vision.upload && image) {
    vision.upload = vision.latest
      ? { image, view: 'BACK', captureId: uuid.v4(), revision: vision.latest.revision }
      : { image, view: 'FRONT', captureId: draftId, revision: 0 };
  }
  const upload = vision.upload;
  if (!upload) throw new Error('Göndermek için bir fotoğraf seç.');

  // Bağlantı kesilirse aynı fotoğrafı, kimliği ve revision değerini tekrar kullan.
  vision.pending = uploadVisionView(draftId, capture.details.category, upload)
    .then((latest) => {
      vision.latest = latest;
      vision.backSubmitted = upload.view === 'BACK';
      vision.upload = undefined;
      return latest;
    })
    .catch((error) => {
      if (!canRetryRequest(error)) {
        vision.upload = undefined;
        if (upload.view === 'FRONT') vision.draftId = undefined;
      }
      throw error;
    })
    .finally(() => { vision.pending = undefined; });
  return vision.pending;
}

export async function saveVisionCapture(vision: VisionCapture, details: ClothingDraft) {
  const draft = vision.latest;
  if (!draft || draft.status !== 'READY') throw new Error('Önce fotoğraf analizinin tamamlanmasını bekle.');
  vision.confirming ??= confirmVisionDraft(draft.draftId, draft.revision, details)
    .then((item) => {
      vision.confirmed = true;
      return item;
    })
    .finally(() => { vision.confirming = undefined; });
  return vision.confirming;
}

export async function discardVisionCapture(vision: VisionCapture) {
  await vision.pending?.catch(() => undefined);
  await vision.confirming?.catch(() => undefined);
  if (!vision.draftId || vision.confirmed) return;
  try {
    const latest = await fetchVisionDraft(vision.draftId);
    if (latest.status !== 'SAVED' && latest.status !== 'CANCELLED') {
      await discardVisionDraft(latest.draftId, latest.revision);
    }
  } catch (error) {
    if (!(error instanceof ApiError && (error.status === 404 || error.status === 410))) throw error;
  }
}
