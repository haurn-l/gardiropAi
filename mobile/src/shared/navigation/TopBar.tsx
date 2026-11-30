import { View, StyleSheet, Pressable } from 'react-native';
import { router } from 'expo-router';
import { Text } from '../ui/Text';
import { colors } from '../theme/tokens';
import { useStore } from '../state/store';

export function TopBar() {
  const name = useStore('preferences').name;
  return (
    <View style={styles.bar}>
      <View style={styles.brand}>
        <Text style={styles.wordmark}>Gardırop</Text>
        <View style={styles.tag}>
          <Text style={styles.tagText}>AI</Text>
        </View>
      </View>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel="Profil ve tercihler"
        onPress={() => router.push('/profile')}
        style={styles.avatar}
      >
        <Text variant="strong" style={{ color: colors.accentInk }}>
          {name ? name[0].toLocaleUpperCase('tr-TR') : 'G'}
        </Text>
      </Pressable>
    </View>
  );
}
const styles = StyleSheet.create({
  bar: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingVertical: 16,
    marginBottom: 8,
  },
  brand: { flexDirection: 'row', alignItems: 'center', gap: 7 },
  wordmark: { fontSize: 25, lineHeight: 31, fontWeight: '700', letterSpacing: -0.9 },
  tag: { backgroundColor: colors.accent, paddingHorizontal: 7, paddingVertical: 3, borderRadius: 7 },
  tagText: { color: colors.accentInk, fontSize: 11, lineHeight: 16, fontWeight: '700' },
  avatar: {
    width: 44,
    height: 44,
    borderRadius: 16,
    backgroundColor: colors.accent,
    alignItems: 'center',
    justifyContent: 'center',
  },
});
