import type { Clothing } from '../../wardrobe/model/types';
import type { ChatDetail, ChatTurn } from './chat';
import type { OutfitSuggestion, ThreadMessage } from './outfitReply';

export type OutfitSnapshot = { version: number; itemIds: number[] };
export type OutfitHistory = Partial<Record<number, OutfitSnapshot>>;

export function getReplySnapshot(turn: ChatTurn, content: string) {
  const prompt = turn.chat.messages.at(-2);
  const reply = turn.chat.messages.at(-1);
  // Bir tekrar isteği daha sonra atılmış mesajları da döndürebilir.
  if (turn.status !== 'OUTFIT' || reply?.senderRole !== 'AI'
      || prompt?.senderRole !== 'USER' || prompt.content !== content) return undefined;
  const { version, items } = turn.chat.draft;
  if (!items.length) return undefined;
  return { messageId: reply.id, snapshot: { version, itemIds: items.map((item) => item.clothingItemId) } };
}

export function outfitFromIds(
  itemIds: number[], wardrobe: ReadonlyMap<number, Clothing>, title = 'Önerilen kombin',
): OutfitSuggestion {
  return {
    title, sample: false,
    pieces: itemIds.map((id) => wardrobe.get(id) ?? { id: String(id), name: 'Silinmiş Kıyafet', image: '' }),
  };
}

export function getOutfitCards(chat: ChatDetail, history: OutfitHistory, wardrobe: Clothing[]) {
  const available = new Map(wardrobe.map((item) => [Number(item.id), item]));
  const draftIds = chat.draft.items.map((item) => item.clothingItemId);
  let activeMessageId: number | undefined;

  const messages: ThreadMessage[] = chat.messages.map((message) => {
    const snapshot = history[message.id];
    if (message.senderRole !== 'AI' || !snapshot) return message;
    if (snapshot.version === chat.draft.version && snapshot.itemIds.length === draftIds.length
        && snapshot.itemIds.every((id, index) => id === draftIds[index])) activeMessageId = message.id;
    return { ...message, outfit: outfitFromIds(snapshot.itemIds, available) };
  });

  // Eski API, mesaj başına parçaları vermiyor. Güncel taslağı ayrı göstererek yanlış mesaja bağlama.
  if (activeMessageId === undefined && draftIds.length) {
    activeMessageId = -2 - chat.draft.version;
    messages.push({
      id: activeMessageId, senderRole: 'AI', content: '', createdAt: '',
      outfit: outfitFromIds(draftIds, available, 'Güncel kombin'),
    });
  }

  return { messages, activeMessageId };
}
