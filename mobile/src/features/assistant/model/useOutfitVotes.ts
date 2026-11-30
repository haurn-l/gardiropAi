import { useEffect, useRef, useState } from 'react';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { toggleOutfitVote, type OutfitVote, type OutfitVotes } from './outfitVote';

function decodeVotes(value: string | null): OutfitVotes {
  const parsed: unknown = value ? JSON.parse(value) : null;
  if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) return {};
  return Object.fromEntries(Object.entries(parsed).filter(
    ([id, vote]) => /^-?\d+$/.test(id) && (vote === 'like' || vote === 'dislike'),
  ));
}

export function useOutfitVotes(storageKey?: string) {
  const [votes, setVotes] = useState<OutfitVotes | null>(storageKey ? null : {});
  const current = useRef<OutfitVotes | null>(storageKey ? null : {});
  const writes = useRef(Promise.resolve());
  const [failedId, setFailedId] = useState<number>();

  useEffect(() => {
    if (!storageKey) return;
    let active = true;
    void AsyncStorage.getItem(storageKey)
      .then(decodeVotes)
      .catch(() => ({}))
      .then((stored) => {
        if (!active) return;
        current.current = stored;
        setVotes(stored);
      });
    return () => { active = false; };
  }, [storageKey]);

  function vote(id: number, choice: OutfitVote) {
    if (!current.current) return;
    const next = toggleOutfitVote(current.current, id, choice);
    current.current = next;
    setVotes(next);
    setFailedId(undefined);

    if (storageKey) {
      // Hızlı oy değişikliklerinde son seçimin sırası korunur.
      writes.current = writes.current
        .then(() => AsyncStorage.setItem(storageKey, JSON.stringify(next)))
        .catch(() => { if (current.current === next) setFailedId(id); });
    }
  }

  return { votes, vote, failedId };
}
