import { File } from 'expo-file-system';
import { api } from '../../../shared/api/server';
import { getCapture, type Capture } from '../model/captureDraft';
import { detailsBody, type ClothingResponse } from '../../wardrobe/services/clothingApi';

async function save(capture: Capture, image: string) {
  if (!capture.uploadId) {
    const body = new FormData();
    // Expo dosyayı URI üzerinden okur ve multipart sınırını kendisi oluşturur.
    body.append('photo', new File(image));
    const draft = await api<{ uploadId: string }>('/api/clothes/photo-drafts', { method: 'POST', body });
    capture.uploadId = draft.uploadId;
  }
  // Onay cevabı kaybolursa aynı taslakla tekrar denemek ikinci bir kıyafet oluşturmaz.
  const record = await api<ClothingResponse>(`/api/clothes/photo-drafts/${capture.uploadId}/confirm`, {
    method: 'POST',
    body: detailsBody(capture.details),
  });
  capture.confirmed = true;
  return record;
}
export async function uploadCapture() {
  const capture = getCapture();
  if (!capture?.image) throw new Error('Önce kıyafet bilgilerini ve fotoğrafı tamamla.');
  capture.pending ??= save(capture, capture.image).catch((error) => {
    capture.pending = undefined;
    throw error;
  });
  return capture.pending;
}
export async function discardCapture(capture = getCapture()) {
  if (!capture) return;
  await capture.pending?.catch(() => undefined);
  if (!capture.confirmed && capture.uploadId) {
    await api<void>(`/api/clothes/photo-drafts/${capture.uploadId}`, { method: 'DELETE' });
    capture.uploadId = undefined;
  }
}
