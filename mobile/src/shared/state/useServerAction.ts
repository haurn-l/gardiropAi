import { useEffect, useRef, useState } from 'react';
import { Alert } from 'react-native';

export function useServerAction() {
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  const lock = useRef(false);
  const [busy, setBusy] = useState(false);
  async function run<T>(request: () => Promise<T>, onSaved?: (value: T) => void) {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    try {
      const value = await request();
      if (mounted.current) onSaved?.(value);
    } catch (error) {
      Alert.alert('İşlem tamamlanamadı', error instanceof Error ? error.message : 'Tekrar dene.');
    } finally {
      lock.current = false;
      if (mounted.current) setBusy(false);
    }
  }
  return { run, busy };
}
