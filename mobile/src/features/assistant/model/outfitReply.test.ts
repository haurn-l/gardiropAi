import { expect, it } from 'vitest';
import { applyReplyEvent, createReplySteps, type OutfitSuggestion, type ThreadMessage } from './outfitReply';
import { toggleOutfitVote } from './outfitVote';

const outfit: OutfitSuggestion = {
  title: 'Ofis',
  sample: false,
  pieces: [
    { id: '3', name: 'Gömlek', image: '', category: 'UST_GIYIM' },
    { id: '1', name: 'Pantolon', image: '', category: 'ALT_GIYIM' },
    { id: '2', name: 'Ayakkabı', image: '', category: 'AYAKKABI' },
  ],
};

it('parçaları verilen sırada gösterir, sonra metni boşluklarıyla birleştirir', () => {
  const message: ThreadMessage = {
    id: 1, senderRole: 'AI', content: '', createdAt: '', streaming: true,
    outfit: { ...outfit, pieces: [], pieceCount: outfit.pieces.length },
  };
  const text = 'Üç parça seçtim.\nÇantayı da ekleyebilirsin. ';
  const steps = createReplySteps(outfit, text);
  const states = steps.reduce<ThreadMessage[]>(
    (all, step) => [...all, applyReplyEvent(all.at(-1) ?? message, step.event)],
    [],
  );

  expect(states.slice(0, 3).map((state) => state.outfit?.pieces.map(({ id }) => id))).toEqual([
    ['3'], ['3', '1'], ['3', '1', '2'],
  ]);
  expect(states.slice(0, 3).every((state) => state.content === '')).toBe(true);
  expect(states[3].content).toBe('Üç');
  expect(states.at(-1)).toMatchObject({ content: text, streaming: false });
  expect(states.slice(0, -1).every((state) => state.streaming)).toBe(true);
});

it('beğenme ve beğenmeme arasında geçer, aynı seçime tekrar basınca oyu kaldırır', () => {
  const first = toggleOutfitVote({}, 1, 'like');
  const switched = toggleOutfitVote(first, 1, 'dislike');
  expect(first).toEqual({ 1: 'like' });
  expect(switched).toEqual({ 1: 'dislike' });
  expect(toggleOutfitVote(switched, 1, 'dislike')).toEqual({});
});
