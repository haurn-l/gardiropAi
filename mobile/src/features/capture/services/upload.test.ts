import { beforeEach, describe, expect, it, vi } from 'vitest';
import { startCapture, clearCapture, takePhoto } from '../model/captureDraft';
import { uploadCapture } from './upload';
import { api } from '../../../shared/api/server';

vi.mock('expo-file-system', () => ({
  File: class extends Blob {
    readonly name = 'kiyafet.jpg';
    constructor(uri: string) {
      super([uri], { type: 'image/jpeg' });
    }
  },
}));
vi.mock('../../../shared/api/server', () => ({ api: vi.fn() }));
const details = { name: 'Kot', category: 'ALT_GIYIM', color: 'Mavi', season: 'YAZ' } as const;
beforeEach(() => {
  clearCapture();
  vi.resetAllMocks();
});
describe('fotoğraftan önce seçilen özellikler', () => {
  it('özellikler veya fotoğraf eksikse istek göndermez', async () => {
    await expect(uploadCapture()).rejects.toThrow();
    startCapture(details);
    await expect(uploadCapture()).rejects.toThrow();
    expect(api).not.toHaveBeenCalled();
  });
  it('onayı tekrar denerken fotoğrafı ikinci kez yüklemez', async () => {
    startCapture(details);
    takePhoto('file:///wardrobe.jpg');
    vi.mocked(api)
      .mockResolvedValueOnce({ uploadId: 'abc' })
      .mockRejectedValueOnce(new Error('Ağ'))
      .mockResolvedValueOnce({ id: 5 });
    await expect(uploadCapture()).rejects.toThrow('Ağ');
    await expect(uploadCapture()).resolves.toEqual({ id: 5 });
    expect(api).toHaveBeenCalledTimes(3);
    const [path, init] = vi.mocked(api).mock.calls[2];
    expect(path).toBe('/api/clothes/photo-drafts/abc/confirm');
    expect(JSON.parse(String(init?.body))).toMatchObject(details);
  });
});
