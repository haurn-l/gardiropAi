import { ScrollView, StyleSheet, View, useWindowDimensions, type ViewStyle } from 'react-native';
import type { ReactNode } from 'react';
import { layout } from '../theme/tokens';

export function Page({ children, style }: { children: ReactNode; style?: ViewStyle }) {
  const wide = useWindowDimensions().width >= layout.wide;
  return (
    <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={styles.scroll}>
      <View style={[styles.content, { paddingHorizontal: wide ? 40 : 20 }, style]}>{children}</View>
    </ScrollView>
  );
}
const styles = StyleSheet.create({
  scroll: { flexGrow: 1 },
  content: { width: '100%', maxWidth: layout.content, alignSelf: 'center', paddingBottom: 40, gap: 20 },
});
