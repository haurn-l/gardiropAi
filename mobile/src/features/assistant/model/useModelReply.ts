import { useEffect, useRef, useState } from 'react';
import type { Clothing } from '../../wardrobe/model/types';
import type { ChatTurn, ChatWeather } from './chat';
import { applyReplyEvent, createReplySteps, type OutfitSuggestion, type ThreadMessage } from './outfitReply';
import { useReducedMotion } from './useReducedMotion';

export function useModelReply() {
  const reduceMotion = useReducedMotion();
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const [replies, setReplies] = useState<Record<number, ThreadMessage>>({});
  const [weather, setWeather] = useState<ChatWeather | null>(null);

  useEffect(() => () => {
    if (timer.current !== null) clearTimeout(timer.current);
  }, []);

  function receive(turn: ChatTurn, wardrobe: Clothing[]) {
    setWeather(turn.weather);
    const reply = turn.chat.messages.at(-1);
    if (!reply || reply.senderRole !== 'AI') return;
    if (timer.current !== null) clearTimeout(timer.current);
    const available = new Map(wardrobe.map((item) => [Number(item.id), item]));
    const pieces = turn.chat.draft.items.flatMap(({ clothingItemId }) => {
      const item = available.get(clothingItemId);
      return item ? [item] : [];
    });
    const outfit: OutfitSuggestion | undefined = turn.status === 'OUTFIT' && pieces.length
      ? { title: 'Önerilen kombin', pieces, sample: false, pieceCount: turn.chat.draft.items.length }
      : undefined;
    if (reduceMotion) {
      setReplies((history) => ({ ...history, [reply.id]: { ...reply, outfit } }));
      return;
    }

    // Backend tüm mesajı döndürür. Ekranda önce kıyafetleri, sonra metni aç.
    let visible: ThreadMessage = {
      ...reply, content: '', outfit: outfit && { ...outfit, pieces: [] }, streaming: true,
    };
    const steps = createReplySteps(outfit, reply.content);
    const first = visible;
    setReplies((history) => ({ ...history, [reply.id]: first }));
    function reveal(index: number) {
      const step = steps[index];
      timer.current = setTimeout(() => {
        visible = applyReplyEvent(visible, step.event);
        const frame = visible;
        setReplies((history) => ({ ...history, [frame.id]: frame }));
        if (index + 1 < steps.length) reveal(index + 1);
        else timer.current = null;
      }, step.after);
    }
    reveal(0);
  }

  return { replies, weather, receive };
}
