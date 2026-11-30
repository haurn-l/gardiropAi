import { useCallback, useState } from 'react';
import { Animated, AppState, Easing, StyleSheet, View } from 'react-native';
import { useFocusEffect } from 'expo-router';
import { Text } from '../../../shared/ui/Text';
import { thinkingCycleMs, type ChatStatus as Status } from '../model/chat';
import { chatColors } from '../model/chatTheme';
import { AssistantMark } from './AssistantMark';

const phase = [0, 0.125, 0.25, 0.375, 0.5, 0.625, 0.75, 0.875, 1];

export function ChatStatus({ status, reduceMotion }: { status: Status; reduceMotion: boolean }) {
  if (status === 'sending') {
    return (
      <Text accessibilityLiveRegion="polite" variant="caption" style={styles.sending}>Gönderiliyor…</Text>
    );
  }

  return (
    <View style={styles.thinking}>
      <ThinkingPulse reduceMotion={reduceMotion} />
      <View style={styles.label}>
        <Text variant="label" style={styles.author}>GardıropAI</Text>
        <Text accessibilityLiveRegion="polite" variant="caption" style={styles.status}>Düşünüyor…</Text>
      </View>
    </View>
  );
}

function ThinkingPulse({ reduceMotion }: { reduceMotion: boolean }) {
  const [progress] = useState(() => new Animated.Value(0));
  useFocusEffect(useCallback(() => {
    if (reduceMotion) return;

    // Bir döngünün tamamı native sürücüde çalışır. JS tarafında tur başına çağrı yapılmaz.
    const loop = Animated.loop(Animated.timing(progress, {
      toValue: 1,
      duration: thinkingCycleMs,
      easing: Easing.linear,
      isInteraction: false,
      useNativeDriver: true,
    }));
    let moving = false;
    function sync(state: string) {
      if (state === 'active' && !moving) {
        loop.reset();
        loop.start();
        moving = true;
      } else if (state !== 'active' && moving) {
        loop.stop();
        moving = false;
      }
    }

    sync(AppState.currentState ?? 'active');
    const listener = AppState.addEventListener('change', sync);
    return () => {
      listener.remove();
      loop.stop();
    };
  }, [progress, reduceMotion]));

  return (
    <View aria-hidden style={styles.pulse}>
      {!reduceMotion && (
        <>
          <Animated.View style={[styles.halo, {
            opacity: progress.interpolate({ inputRange: phase, outputRange: [0.24, 0.27, 0.37, 0.5, 0.55, 0.5, 0.37, 0.27, 0.24] }),
            transform: [{ scale: progress.interpolate({ inputRange: phase, outputRange: [0.88, 0.92, 1, 1.1, 1.16, 1.1, 1, 0.92, 0.88] }) }],
          }]} />
          <Animated.View style={[styles.ring, {
            opacity: progress.interpolate({ inputRange: [0, 0.2, 0.62, 1], outputRange: [0, 0.55, 0.35, 0] }),
            transform: [{ scale: progress.interpolate({ inputRange: [0, 1], outputRange: [0.78, 1.21] }) }],
          }]} />
        </>
      )}
      <View style={styles.center}>
        <AssistantMark size={24} />
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  sending: { alignSelf: 'flex-end', color: chatColors.secondary, paddingHorizontal: 3 },
  thinking: { minHeight: 56, alignSelf: 'flex-start', flexDirection: 'row', alignItems: 'center', gap: 11 },
  pulse: { width: 52, height: 52, alignItems: 'center', justifyContent: 'center' },
  center: {
    width: 39, height: 39, borderRadius: 20, backgroundColor: '#F7D8C4',
    alignItems: 'center', justifyContent: 'center',
  },
  halo: { position: 'absolute', width: 46, height: 46, borderRadius: 23, backgroundColor: '#E9A681' },
  ring: { position: 'absolute', width: 45, height: 45, borderRadius: 23, borderWidth: 1.5, borderColor: '#BD6A48' },
  label: { gap: 1 },
  author: { color: chatColors.ink, fontWeight: '700' },
  status: { color: chatColors.brand, fontWeight: '600' },
});
