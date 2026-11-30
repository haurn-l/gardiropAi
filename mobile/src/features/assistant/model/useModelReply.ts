import { useEffect, useRef, useState } from 'react';
import type { ChatTurn, ChatWeather } from './chat';
import { applyReplyEvent, createReplySteps, type OutfitSuggestion, type ThreadMessage } from './outfitReply';
import { useReducedMotion } from './useReducedMotion';

export function useModelReply() {
  const reduceMotion = useReducedMotion();
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const [animatedReply, setAnimatedReply] = useState<ThreadMessage>();
  const [weather, setWeather] = useState<ChatWeather | null>(null);

  useEffect(() => () => {
    if (timer.current !== null) clearTimeout(timer.current);
  }, []);

  function receive(turn: ChatTurn, outfit?: OutfitSuggestion) {
    setWeather(turn.weather);
    const reply = turn.chat.messages.at(-1);
    if (!reply || reply.senderRole !== 'AI') return;
    if (timer.current !== null) clearTimeout(timer.current);
    if (reduceMotion) {
      setAnimatedReply(undefined);
      return;
    }

    // Backend tüm mesajı döndürür. Ekranda önce kıyafetleri, sonra metni aç.
    let visible: ThreadMessage = {
      ...reply, content: '', outfit: outfit && { ...outfit, pieces: [], pieceCount: outfit.pieces.length }, streaming: true,
    };
    const steps = createReplySteps(outfit, reply.content);
    setAnimatedReply(visible);
    function reveal(index: number) {
      const step = steps[index];
      timer.current = setTimeout(() => {
        visible = applyReplyEvent(visible, step.event);
        if (index + 1 < steps.length) {
          setAnimatedReply(visible);
          reveal(index + 1);
        } else {
          timer.current = null;
          setAnimatedReply(undefined);
        }
      }, step.after);
    }
    reveal(0);
  }

  return { animatedReply, weather, receive };
}
