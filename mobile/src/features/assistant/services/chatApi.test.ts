import { beforeEach, expect, it, vi } from 'vitest';
import { confirmDraft, saveDraft, sendTurn, startChat } from './chatApi';
import { togglePiece, toggleLock } from '../model/chat';
const request = vi.hoisted(() => vi.fn());
vi.mock('../../../shared/api/server', () => ({ api: request }));
beforeEach(() => request.mockReset());
it('sohbeti boş nesneyle başlatır ve tam taslağı sunucunun son sürümüyle gönderir', async () => {
  const first = [
    { clothingItemId: 4, locked: true },
    { clothingItemId: 5, locked: false },
  ];
  request
    .mockResolvedValueOnce({ id: 8, draft: { version: 0 } })
    .mockResolvedValueOnce({ version: 3, items: first })
    .mockResolvedValueOnce({ version: 4 });
  const chat = await startChat();
  const draft = await saveDraft(chat.id, chat.draft.version, first);
  const replaced = togglePiece(togglePiece(draft.items, 5), 7);
  const saved = await saveDraft(chat.id, draft.version, replaced);
  await confirmDraft(chat.id, saved.version);
  expect(request.mock.calls.map(([url, init]) => [url, init.method, JSON.parse(init.body)])).toEqual([
    ['/api/v1/chats/start', 'POST', {}],
    ['/api/v1/chats/8/draft', 'PUT', { version: 0, items: first }],
    [
      '/api/v1/chats/8/draft',
      'PUT',
      { version: 3, items: [first[0], { clothingItemId: 7, locked: false }] },
    ],
    ['/api/v1/chats/8/draft/confirm', 'POST', { version: 4 }],
  ]);
});
it('kilitli parça kilidi açılana kadar taslakta kalır', () => {
  const items = [{ clothingItemId: 4, locked: true }];
  expect(togglePiece(items, 4)).toBe(items);
  expect(togglePiece(toggleLock(items, 4), 4)).toEqual([]);
});

it('model turunu güncel sürümle gönderir ve aynı tur yeniden denendiğinde gövdeyi değiştirmez', async () => {
  const turn = { requestId: '61573a74-60ed-46e1-97e5-1d94071e48e2', version: 7, content: 'Bu gömleği kullan' };
  const reply = { status: 'OUTFIT', weather: { source: 'DEMO' }, chat: { draft: { version: 8 }, messages: [] } };
  request.mockRejectedValueOnce(new Error('Ağ hatası')).mockResolvedValueOnce(reply);
  await expect(sendTurn(2, turn)).rejects.toThrow('Ağ hatası');
  await expect(sendTurn(2, turn)).resolves.toEqual(reply);
  expect(request.mock.calls[0]).toEqual(request.mock.calls[1]);
  expect(request.mock.calls[0]).toEqual([
    '/api/v1/chats/2/turns', { method: 'POST', body: JSON.stringify(turn), timeoutMs: 65000 },
  ]);
});
