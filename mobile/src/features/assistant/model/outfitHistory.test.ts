import { expect, it } from 'vitest';
import type { Clothing } from '../../wardrobe/model/types';
import type { ChatDetail, ChatTurn } from './chat';
import { getOutfitCards, getReplySnapshot } from './outfitHistory';

const shirt: Clothing = {
  id: '1', name: 'Polo', image: 'http://wardrobe.test/polo.webp', category: 'UST_GIYIM',
  color: '', season: 'HER_MEVSIM', status: 'KIRLI', favorite: false, rating: 0,
};
const pants: Clothing = { ...shirt, id: '2', name: 'Pantolon', image: 'http://wardrobe.test/pantolon.webp' };
const chat: ChatDetail = {
  id: 1, title: 'Sohbet', createdAt: '',
  messages: [
    { id: 4, senderRole: 'AI', content: 'İlk öneri', createdAt: '' },
    { id: 6, senderRole: 'AI', content: 'Yeni öneri', createdAt: '' },
    { id: 8, senderRole: 'AI', content: 'Stilin ne?', createdAt: '' },
  ],
  draft: { version: 2, savedCombineId: null, items: [{ clothingItemId: 2, locked: false }] },
};

it('her öneriyi kendi mesajında ve fotoğrafıyla geri getirir', () => {
  const { messages, activeMessageId } = getOutfitCards(chat, {
    4: { version: 1, itemIds: [1, 3] },
    6: { version: 2, itemIds: [2] },
  }, [shirt, pants]);
  expect(activeMessageId).toBe(6);
  expect(messages[0].outfit?.pieces).toMatchObject([shirt, { name: 'Silinmiş Kıyafet', image: '' }]);
  expect(messages[1].outfit?.pieces).toEqual([pants]);
  expect(messages[2].outfit).toBeUndefined();
});

it('eski taslağı ayrı gösterir ve son metne yanlış kıyafet atamaz', () => {
  const { messages, activeMessageId } = getOutfitCards(chat, {}, [pants]);
  expect(messages.slice(0, -1)).toEqual(chat.messages);
  expect(messages.at(-1)).toMatchObject({ id: activeMessageId, outfit: { title: 'Güncel kombin', pieces: [pants] } });
});

it('taslak değiştiğinde eski fotoğrafları korur ve yalnızca güncel kartı etkinleştirir', () => {
  const { messages, activeMessageId } = getOutfitCards(chat, { 6: { version: 2, itemIds: [1] } }, [shirt, pants]);
  expect(activeMessageId).not.toBe(6);
  expect(messages[1].outfit?.pieces).toEqual([shirt]);
  expect(messages.at(-1)?.outfit?.pieces).toEqual([pants]);
});

it('yalnızca kombin döndüren model turlarını saklar', () => {
  const prompt = { id: 7, senderRole: 'USER', content: 'Günlük kombin', createdAt: '' };
  const turn: ChatTurn = {
    chat: { ...chat, messages: [prompt, chat.messages[2]] },
    status: 'OUTFIT', narrationStatus: null, weather: null,
  };
  expect(getReplySnapshot(turn, prompt.content)).toEqual({ messageId: 8, snapshot: { version: 2, itemIds: [2] } });
  expect(getReplySnapshot({ ...turn, status: 'NEEDS_CLARIFICATION' }, prompt.content)).toBeUndefined();
  expect(getReplySnapshot(turn, 'Başka bir istek')).toBeUndefined();
});
