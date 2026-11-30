import { useCallback, useRef, useState } from 'react';
import { AppState } from 'react-native';
import { useFocusEffect } from 'expo-router';
import { fetchVisionDraft } from '../services/visionApi';
import type { VisionCapture } from './visionDraft';

const intervalMs = 2000;
const maxWaitMs = 180000;

export function useVisionProgress(vision: VisionCapture) {
  const [draft, setDraft] = useState(vision.latest);
  const [error, setError] = useState('');
  const retryPoll = useRef<(() => void) | undefined>(undefined);
  const retry = () => retryPoll.current?.();

  useFocusEffect(useCallback(() => {
    let request: AbortController | undefined;
    let timer: ReturnType<typeof setTimeout> | undefined;

    function stop() {
      request?.abort();
      clearTimeout(timer);
    }

    function start() {
      stop();
      const id = vision.draftId;
      if (!id || !vision.backSubmitted || AppState.currentState === 'background') return;
      const latest = vision.latest;
      if (latest && ['READY', 'FAILED', 'CANCELLED', 'SAVED'].includes(latest.status)) return;
      const controller = new AbortController();
      request = controller;
      const deadline = Date.now() + maxWaitMs;
      setError('');

      async function read() {
        if (!id || controller.signal.aborted) return;
        try {
          const next = await fetchVisionDraft(id, controller.signal);
          if (controller.signal.aborted) return;
          vision.latest = next;
          setDraft(next);
          if (next.status !== 'WAITING_VIEWS' && next.status !== 'PROCESSING') return;
          if (Date.now() >= deadline) setError('Analiz sürüyor. Sonucu tekrar kontrol edebilirsin.');
          else timer = setTimeout(() => void read(), intervalMs);
        } catch (cause) {
          if (!controller.signal.aborted) {
            setError(cause instanceof Error ? cause.message : 'Analiz sonucu alınamadı.');
          }
        }
      }
      void read();
    }

    retryPoll.current = start;
    start();
    const subscription = AppState.addEventListener('change', (state) => {
      if (state === 'active') start();
      else stop();
    });
    return () => {
      retryPoll.current = undefined;
      stop();
      subscription.remove();
    };
  }, [vision]));

  return { draft, error, retry };
}
