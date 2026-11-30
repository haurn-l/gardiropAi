import { useEffect, useRef, useState } from 'react';
import { uuid } from 'expo';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { ApiError, canRetryRequest } from '../../../shared/api/client';
import { apiUrl, userId } from '../../../shared/api/server';
import { sendTurn } from '../services/chatApi';
import type { ChatMessage, ChatTurn, TurnRequest } from './chat';

export function useChatSend(
  id: number, version: number | undefined, onSaved: (result: ChatTurn, content: string) => void, reload: () => void,
) {
  const key = `gardiropai:turn:${apiUrl}:${userId}:${id}`;
  const sending = useRef(false);
  const mounted = useRef(false);
  const [queued, setQueued] = useState<TurnRequest | null>(null);
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState('');
  const [readAttempt, setReadAttempt] = useState(0);

  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; };
  }, []);

  useEffect(() => {
    let active = true;
    void AsyncStorage.getItem(key).then((value) => {
      if (!active) return;
      setQueued(value ? JSON.parse(value) as TurnRequest : null);
      setLoading(false);
    }).catch(() => {
      if (active) setError('Bekleyen mesaj okunamadı.');
    });
    return () => { active = false; };
  }, [key, readAttempt]);

  async function sendRequest(turn: TurnRequest, newRequest: boolean) {
    if (sending.current) return false;
    sending.current = true;
    setError('');
    setWorking(true);
    setQueued(turn);
    try {
      // Sunucuya ulaşmadan önce sakla. Aynı UUID ile tekrar göndermek ikinci mesaj oluşturmaz.
      if (newRequest) {
        try {
          await AsyncStorage.setItem(key, JSON.stringify(turn));
        } catch {
          setQueued(null);
          setError('Mesaj cihazda kaydedilemedi. Tekrar dene.');
          return false;
        }
      }
      const response = await sendTurn(id, turn);
      await AsyncStorage.removeItem(key).catch(() => undefined);
      setQueued(null);
      if (mounted.current) onSaved(response, turn.content);
      return true;
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Mesaj gönderilemedi.');
      if (canRetryRequest(cause)) return true;
      await AsyncStorage.removeItem(key).catch(() => undefined);
      setQueued(null);
      if (mounted.current && cause instanceof ApiError && cause.status === 409) reload();
      return false;
    } finally {
      sending.current = false;
      setWorking(false);
    }
  }

  const pending: ChatMessage | undefined = queued
    ? { id: -1, senderRole: 'USER', content: queued.content, createdAt: '' }
    : undefined;
  function retry() {
    if (working) return;
    if (queued) void sendRequest(queued, false);
    else if (loading) {
      setError('');
      setReadAttempt((value) => value + 1);
    }
  }

  return {
    send: (content: string) => version !== undefined && !queued && !loading
      ? sendRequest({ requestId: uuid.v4(), version, content }, true)
      : false,
    ready: !loading,
    pending,
    working,
    error,
    retry,
    retryAvailable: !working && (!!queued || (loading && !!error)),
  };
}
