import { Pressable, View, StyleSheet } from 'react-native';
import { router } from 'expo-router';
import type { Outfit } from '../model/outfits';
import { formatOutfitDate } from '../model/outfitDate';
import { GarmentImage } from '../../wardrobe/components/GarmentImage';
import { Text } from '../../../shared/ui/Text';
import { Icon } from '../../../shared/ui/Icon';
import { IconButton } from '../../../shared/ui/IconButton';
import { colors } from '../../../shared/theme/tokens';

export function OutfitCard({ outfit, onDelete }: { outfit: Outfit; onDelete: () => void }) {
  return (
    <View>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={`${outfit.name}, kombini aç`}
        onPress={() => router.push(`/outfit/${outfit.id}`)}
        style={({ pressed }) => [styles.card, pressed && { opacity: 0.8 }]}
      >
        <View style={styles.collage}>
          {outfit.items.slice(0, 3).map((item) => (
            <GarmentImage key={item.id} image={item.image} label={item.name} style={styles.image} />
          ))}
        </View>
        <View style={styles.copy}>
          <View style={{ flex: 1, gap: 4 }}>
            <Text variant="heading">{outfit.name}</Text>
            <Text variant="caption" muted>
              {formatOutfitDate(outfit.createdAt)}{' '}
              · {outfit.items.length} parça
            </Text>
            <Text variant="caption">
              Kaydedildi
              {outfit.rating ? ` · ★ ${outfit.rating}/5` : ''}
              {outfit.favorite ? ' · Favori' : ''}
            </Text>
          </View>
          <Icon name="arrow" />
        </View>
      </Pressable>
      <View style={{ position: 'absolute', top: 10, right: 10 }}>
        <IconButton icon="trash" label={`${outfit.name} kombini sil`} onPress={onDelete} />
      </View>
    </View>
  );
}
const styles = StyleSheet.create({
  card: {
    backgroundColor: colors.surface,
    borderRadius: 20,
    overflow: 'hidden',
    borderWidth: 1,
    borderColor: colors.line,
  },
  collage: { flexDirection: 'row', gap: 3, height: 180 },
  image: { flex: 1 },
  copy: { padding: 20, flexDirection: 'row', gap: 16, alignItems: 'center' },
});
