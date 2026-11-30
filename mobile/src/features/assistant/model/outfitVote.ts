export type OutfitVote = 'like' | 'dislike';
export type OutfitVotes = Partial<Record<number, OutfitVote>>;

export function toggleOutfitVote(votes: OutfitVotes, id: number, choice: OutfitVote): OutfitVotes {
  const next = { ...votes };
  if (next[id] === choice) delete next[id];
  else next[id] = choice;
  return next;
}
