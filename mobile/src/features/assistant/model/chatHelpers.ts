import type { Clothing } from '../../wardrobe/model/types';
import { parseOutfitTimestamp } from '../../outfits/model/outfitDate';
import type { ChatSummary } from './chat';

export const MAX_CHAT_PROMPT_LENGTH = 2000;

export type PromptValidationResult =
  | { ok: true; text: string }
  | { ok: false; error: string };

/**
 * Kullanıcı mesajını kırpar; boş veya sınır üstü metinleri reddeder.
 */
export function validateChatPrompt(raw: string): PromptValidationResult {
  const text = raw.trim();
  if (text.length === 0) {
    return { ok: false, error: 'Göndermek için bir mesaj yaz.' };
  }
  if (text.length > MAX_CHAT_PROMPT_LENGTH) {
    return {
      ok: false,
      error: `Mesaj en fazla ${MAX_CHAT_PROMPT_LENGTH} karakter olabilir.`,
    };
  }
  return { ok: true, text };
}

/**
 * Kombin önerisinde kullanılabilecek yalnızca temiz durumdaki kıyafetleri döndürür.
 * Kirli veya kullanım dışı parçalar öneri havuzuna alınmaz.
 */
export function selectEligibleWardrobe(
  wardrobe: readonly Clothing[]
): Clothing[] {
  return wardrobe.filter((item) => item.status === 'TEMIZ');
}

// Geçmiş ucu createdAt alanı döndürür. Geçersiz zamanlar listenin sonuna gider.
export function sortConversationsByCreated(conversations: readonly ChatSummary[]): ChatSummary[] {
  const timestamp = (chat: ChatSummary) => parseOutfitTimestamp(chat.createdAt) ?? -Infinity;
  return [...conversations].sort((a, b) => timestamp(b) - timestamp(a) || b.id - a.id);
}
