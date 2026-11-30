import { useRef, useState } from 'react';
import { sendMessage } from '../services/chatApi';
import type { ChatMessage } from './chat';

export function useChatSend(id: number, onSaved: (message: ChatMessage) => void) {
  const sending = useRef(false);
  const [pending, setPending] = useState<ChatMessage>();
  const [error, setError] = useState('');

  async function send(content: string) {
    if (sending.current) return false;
    sending.current = true;
    setError('');
    setPending({ id: -1, senderRole: 'USER', content, createdAt: new Date().toISOString() });
    try {
      onSaved(await sendMessage(id, content));
      return true;
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Mesaj gönderilemedi.');
      return false;
    } finally {
      sending.current = false;
      setPending(undefined);
    }
  }

  return { send, pending, error };
}
