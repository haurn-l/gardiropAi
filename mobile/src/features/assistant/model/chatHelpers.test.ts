import { describe, expect, it } from 'vitest';
import type { Clothing } from '../../wardrobe/model/types';
import {
  MAX_CHAT_PROMPT_LENGTH,
  selectEligibleWardrobe,
  sortConversationsByCreated,
  validateChatPrompt,
} from './chatHelpers';

function makeClothing(id: string, status: Clothing['status']): Clothing {
  return {
    id, status, name: `Parça ${id}`, category: 'UST_GIYIM', color: 'Siyah',
    season: 'ILKBAHAR', favorite: false, rating: 0, image: '',
  };
}

describe('chatHelpers', () => {
  it('boş veya sınır üstü mesajları reddeder, geçerli mesajı kırpar', () => {
    expect(validateChatPrompt('   ').ok).toBe(false);
    expect(validateChatPrompt('a'.repeat(MAX_CHAT_PROMPT_LENGTH + 1)).ok).toBe(false);
    expect(validateChatPrompt('  Akşam yemeği için öneri  ')).toEqual({
      ok: true,
      text: 'Akşam yemeği için öneri',
    });
  });

  it('öneri havuzuna yalnızca TEMIZ kıyafetleri alır ve girdiyi değiştirmez', () => {
    const wardrobe = Object.freeze([
      makeClothing('c1', 'TEMIZ'),
      makeClothing('c2', 'KIRLI'),
      makeClothing('c3', 'KULLANIM_DISI'),
      makeClothing('c4', 'TEMIZ'),
    ]);

    const eligible = selectEligibleWardrobe(wardrobe);

    expect(eligible.map((item) => item.id)).toEqual(['c1', 'c4']);
    expect(wardrobe).toHaveLength(4);
  });

  it('backend sohbet özetlerini oluşturulma tarihine göre sıralar', () => {
    const list = Object.freeze([
      { id: 2, title: 'Eşit tarih', createdAt: '2026-11-20T10:00:00' },
      { id: 1, title: 'Geçersiz tarih', createdAt: 'geçersiz' },
      { id: 3, title: 'Eşit tarih', createdAt: '2026-11-20T10:00:00' },
      { id: 4, title: 'En yeni', createdAt: '2026-11-29T10:00:00' },
    ]);
    expect(sortConversationsByCreated(list).map(({ id }) => id)).toEqual([4, 3, 2, 1]);
    expect(list.map(({ id }) => id)).toEqual([2, 1, 3, 4]);
  });
});
