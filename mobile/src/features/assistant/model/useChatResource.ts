import { useCallback, useRef, useState } from 'react';
import { AppState } from 'react-native';
import { useFocusEffect } from 'expo-router';

export function useChatResource<T>(read: () => Promise<T>) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState('');
  const generation = useRef(0);
  const reload = useCallback(async () => {
    const current = ++generation.current;
    setError('');
    try {
      const value = await read();
      if (current === generation.current) setData(value);
    } catch (e) {
      if (current === generation.current)
        setError(e instanceof Error ? e.message : 'Sohbet yüklenemedi.');
    }
  }, [read]);
  useFocusEffect(
    useCallback(() => {
      void reload();
      let previous = AppState.currentState;
      const sub = AppState.addEventListener('change', (state) => {
        if (state === 'active' && previous && previous !== 'active') void reload();
        previous = state;
      });
      return () => {
        generation.current++;
        sub.remove();
      };
    }, [reload]),
  );
  function update(change: (current: T) => T) {
    // Yazma işleminden önce başlayan bir okuma, sunucunun yeni yanıtını ezmemeli.
    generation.current++;
    setData((current) => (current === null ? null : change(current)));
  }
  return { data, error, reload, update };
}
