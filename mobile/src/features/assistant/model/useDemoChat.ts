import { useEffect, useRef, useState } from 'react';
import { fetchClothes } from '../../wardrobe/services/clothingApi';
import type { Clothing } from '../../wardrobe/model/types';
import { demoReplyDelay, suggestDemoOutfit } from './demoChat';
import { applyReplyEvent, createReplySteps, type ThreadMessage } from './outfitReply';

export function useDemoChat() {
  const wardrobe = useRef<Clothing[]>([]);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const nextId = useRef(1);
  const [messages, setMessages] = useState<ThreadMessage[]>([]);
  const [thinking, setThinking] = useState(false);

  useEffect(() => {
    let active = true;
    void fetchClothes('TEMIZ')
      .then((items) => { if (active) wardrobe.current = items; })
      .catch(() => undefined);
    return () => {
      active = false;
      if (timer.current !== null) clearTimeout(timer.current);
      timer.current = null;
    };
  }, []);

  function createMessage(senderRole: string, content: string): ThreadMessage {
    return { id: nextId.current++, senderRole, content, createdAt: new Date().toISOString() };
  }

  function beginReply(prompt: string) {
    const outfit = suggestDemoOutfit(prompt, wardrobe.current);
    const text = outfit.title === 'Ofise uygun kombin'
      ? 'Ofis için sade bir eşleşme seçtim. İstersen görünümü tek bir aksesuarla tamamlayabilirsin.'
      : 'Günlük kullanım için rahat bir eşleşme seçtim. Hava serinlerse üzerine ince bir katman ekleyebilirsin.';
    const [first, ...remaining] = createReplySteps(outfit, text);
    const message = applyReplyEvent({
      ...createMessage('AI', ''),
      outfit: { ...outfit, pieces: [], pieceCount: outfit.pieces.length },
      streaming: true,
    }, first.event);
    setMessages((history) => [...history, message]);
    setThinking(false);

    function deliver(index: number) {
      const step = remaining[index];
      timer.current = setTimeout(() => {
        setMessages((history) => {
          const last = history.at(-1);
          return last?.id === message.id
            ? [...history.slice(0, -1), applyReplyEvent(last, step.event)] : history;
        });
        if (step.event.type === 'done') timer.current = null;
        else deliver(index + 1);
      }, step.after);
    }
    if (remaining.length) deliver(0);
    else timer.current = null;
  }

  function send(input: string) {
    const prompt = input.trim();
    if (!prompt || timer.current !== null) return false;

    const message = createMessage('USER', prompt);
    setMessages((history) => [...history, message]);
    setThinking(true);
    timer.current = setTimeout(() => beginReply(prompt), demoReplyDelay);
    return true;
  }

  return { messages, thinking, send };
}
