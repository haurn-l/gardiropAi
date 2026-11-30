import { beforeEach, expect, it, vi } from 'vitest';
import { ApiError } from '../../../shared/api/client';
import { api } from '../../../shared/api/server';
import type { Capture } from '../model/captureDraft';
import { applyVisionSuggestions, type VisionDraft } from '../model/visionDraft';
import { saveVisionCapture, sendVisionPhoto } from './visionCapture';

const generateId = vi.hoisted(() => vi.fn());
vi.mock('expo', () => ({ uuid: { v4: generateId } }));
vi.mock('expo-file-system', () => ({
  File: class extends Blob {
    constructor(uri: string) {
      super([uri], { type: 'image/jpeg' });
    }
  },
}));
vi.mock('../../../shared/api/server', () => ({ api: vi.fn() }));

const details = { name: 'Gömlek', category: 'UST_GIYIM', color: 'Krem', season: 'YAZ' } as const;
const front = {
  draftId: 'front-key', revision: 2, status: 'WAITING_VIEWS', category: 'UST_GIYIM', views: { FRONT: 'READY' },
} satisfies VisionDraft;
const ready = {
  ...front, status: 'READY', revision: 5,
  views: { ...front.views, BACK: 'READY' },
  frontImageUrl: '/front?revision=5', backImageUrl: '/back?revision=5',
  suggestions: { color: 'Ekru', subCategory: 'Tişört', season: null, hasPrint: false },
} satisfies VisionDraft;

beforeEach(() => {
  vi.resetAllMocks();
  generateId.mockReturnValueOnce('front-key').mockReturnValueOnce('back-key');
});

it('ön ve arka fotoğrafı aynı taslağa gönderir, tekrar denemede kimlik ve sürüm korunur', async () => {
  const capture: Capture = { details, vision: {} };
  vi.mocked(api)
    .mockResolvedValueOnce(front)
    .mockRejectedValueOnce(new ApiError(null, 'Bağlantı koptu'))
    .mockResolvedValueOnce(ready);
  await sendVisionPhoto(capture, 'file:///front.jpg');
  await expect(sendVisionPhoto(capture, 'file:///back.jpg')).rejects.toThrow('Bağlantı koptu');
  await sendVisionPhoto(capture);
  const [[start, initial], [path, first], [retryPath, retry]] = vi.mocked(api).mock.calls;
  expect([start, initial?.method]).toEqual(['/api/clothes/vision-drafts/start', 'POST']);
  expect((initial?.body as FormData).get('category')).toBe('UST_GIYIM');
  expect((initial?.body as FormData).get('draftId')).toBe(front.draftId);
  expect([path, first?.method, retryPath, retry?.method]).toEqual([
    '/api/clothes/vision-drafts/front-key/views/BACK', 'PUT',
    '/api/clothes/vision-drafts/front-key/views/BACK', 'PUT',
  ]);
  for (const input of [first, retry]) {
    const body = input?.body as FormData;
    expect(body.get('captureId')).toBe('back-key');
    expect(body.get('revision')).toBe('2');
    expect(await (body.get('photo') as Blob).text()).toBe('file:///back.jpg');
  }
  expect(capture.vision?.latest?.revision).toBe(5);
  expect(capture.vision?.backSubmitted).toBe(true);
});

it('READY aşamasında null öneriyi korur ve onaya düzenlenen etiketi son sürümle gönderir', async () => {
  expect(applyVisionSuggestions(details, ready)).toEqual({
    ...details, color: 'Ekru', subCategory: 'Tişört', hasPrint: false,
  });
  vi.mocked(api).mockResolvedValueOnce({ id: 9 });
  await saveVisionCapture({ latest: ready }, { ...applyVisionSuggestions(details, ready), color: 'Mavi' });
  const [[path, request]] = vi.mocked(api).mock.calls;
  expect(path).toBe('/api/clothes/vision-drafts/front-key/confirm');
  expect(JSON.parse(String(request?.body))).toEqual({
    revision: 5, details: { ...details, color: 'Mavi', subCategory: 'Tişört', hasPrint: false, tags: [] },
  });
});
