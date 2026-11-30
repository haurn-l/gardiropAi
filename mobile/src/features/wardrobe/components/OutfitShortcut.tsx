import { View, Pressable, StyleSheet } from 'react-native';
import { useStartChat } from '../../assistant/model/useStartChat';
import { Text } from '../../../shared/ui/Text';
import { Icon } from '../../../shared/ui/Icon';
import { colors } from '../../../shared/theme/tokens';
import { useStore } from '../../../shared/state/store';
import { GarmentImage } from './GarmentImage';

export function OutfitShortcut() {
  const clothes = useStore('clothes');
  const { start, busy } = useStartChat();
  const preview = ['UST_GIYIM', 'ALT_GIYIM'].flatMap((category) => {
    const item = clothes.find((piece) => piece.category === category && piece.status === 'TEMIZ');
    return item ? [item] : [];
  });
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel="Kombin oluştur"
      accessibilityState={{ busy, disabled: busy }}
      disabled={busy}
      onPress={start}
      style={({ pressed }) => [styles.card, pressed && { opacity: 0.85 }]}
    >
      <View style={styles.copy}>
        <Text style={styles.title}>Bugün ne giysem?</Text>
        <Text variant="caption" style={styles.description}>
          GardıropAI’den dolabına uygun bir kombin iste.
        </Text>
        <View style={styles.action}>
          <Text variant="label" style={{ color: colors.accentInk }}>
            {busy ? 'Sohbet açılıyor…' : 'Kombin oluştur'}
          </Text>
          <Icon name="arrow" size={16} color={colors.accentInk} />
        </View>
      </View>
      {!!preview.length && (
        <View style={styles.preview} pointerEvents="none">
          {preview.map((item, index) => (
            <View key={item.id} style={[styles.photo, index === 0 ? styles.back : styles.front]}>
              <GarmentImage image={item.image} label={item.name} style={{ flex: 1, borderRadius: 11 }} />
            </View>
          ))}
        </View>
      )}
    </Pressable>
  );
}
const styles = StyleSheet.create({
  card: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: 18,
    minHeight: 142,
    backgroundColor: colors.accent,
    borderRadius: 22,
    overflow: 'hidden',
  },
  copy: { flex: 1, gap: 7, paddingRight: 8 },
  title: { fontSize: 20, lineHeight: 25, fontWeight: '700', letterSpacing: -0.4 },
  description: { color: '#80685B', maxWidth: 240 },
  action: { flexDirection: 'row', alignItems: 'center', gap: 7, marginTop: 5 },
  preview: { width: 94, height: 108 },
  photo: {
    position: 'absolute',
    width: 67,
    height: 90,
    backgroundColor: colors.white,
    borderRadius: 14,
    padding: 4,
    borderWidth: 1,
    borderColor: '#F1D5C4',
  },
  back: { top: 0, left: 0, transform: [{ rotate: '-10deg' }] },
  front: { top: 17, right: -6, transform: [{ rotate: '10deg' }] },
});
