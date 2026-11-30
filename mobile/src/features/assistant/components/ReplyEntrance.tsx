import { useEffect, useState, type ReactNode } from 'react';
import { Animated, Easing } from 'react-native';

export function ReplyEntrance({ children, animate }: { children: ReactNode; animate: boolean }) {
  const [progress] = useState(() => new Animated.Value(animate ? 0 : 1));

  useEffect(() => {
    if (!animate) {
      progress.setValue(1);
      return;
    }
    const entrance = Animated.timing(progress, {
      toValue: 1,
      duration: 220,
      easing: Easing.out(Easing.cubic),
      useNativeDriver: true,
    });
    entrance.start();
    return () => entrance.stop();
  }, [animate, progress]);

  return (
    <Animated.View style={{
      gap: 8,
      opacity: progress,
      transform: [{ translateY: progress.interpolate({ inputRange: [0, 1], outputRange: [8, 0] }) }],
    }}>
      {children}
    </Animated.View>
  );
}
