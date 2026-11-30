import { useEffect, type ReactNode } from 'react';
import { AppState, StyleSheet, View } from 'react-native';
import { usePathname } from 'expo-router';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { refresh, useStore } from './store';
import { openScreen, screenResource } from './screenData';
import { Feedback } from '../ui/Feedback';
import { Text } from '../ui/Text';
import { Button } from '../ui/Button';
import { colors } from '../theme/tokens';

export function StoreGate({ children }: { children: ReactNode }) {
  const path = usePathname();
  const resource = screenResource(path);
  const loaded = useStore('loaded');
  const errors = useStore('errors');
  const error = resource && errors[resource];
  useEffect(() => {
    void AsyncStorage.removeItem('gardiropai:v1').catch(() => undefined);
    void refresh('preferences');
  }, []);
  useEffect(() => {
    if (AppState.currentState !== 'background') openScreen(resource);
    let previous = AppState.currentState;
    const listener = AppState.addEventListener('change', (next) => {
      if (next === 'active' && previous && previous !== 'active' && resource) void refresh(resource);
      previous = next;
    });
    return () => listener.remove();
  }, [path, resource]);
  return (
    <View style={{ flex: 1 }}>
      {error && (
        <View style={{ paddingHorizontal: 16 }}>
          <Text accessibilityRole="alert">{error}</Text>
          <Button label="Tekrar bağlan" variant="ghost" onPress={() => void refresh(resource)} />
        </View>
      )}
      {children}
      {resource && !loaded[resource] && !error && (
        <View style={[StyleSheet.absoluteFill, { backgroundColor: colors.background }]}>
          <Feedback loading title="Yükleniyor" />
        </View>
      )}
    </View>
  );
}
