import { View, StyleSheet } from 'react-native';
import { TopBar } from '../../../shared/navigation/TopBar';
import { Text } from '../../../shared/ui/Text';
import { colors } from '../../../shared/theme/tokens';
import { OutfitShortcut } from './OutfitShortcut';

type Props = { total: number; ready: number; outfits: number | null };
export function WardrobeOverview({ total, ready, outfits }: Props) {
  return (
    <>
      <TopBar />
      <OutfitShortcut />
      <View style={styles.summary}>
        {[
          [total, 'Parça'],
          [ready, 'Giymeye hazır'],
          [outfits ?? '—', 'Kombin'],
        ].map(([value, label]) => (
          <View key={label} style={styles.stat}>
            <Text style={styles.value}>{value}</Text>
            <Text variant="caption" muted>
              {label}
            </Text>
          </View>
        ))}
      </View>
    </>
  );
}
const styles = StyleSheet.create({
  summary: { flexDirection: 'row', gap: 10, marginTop: 12 },
  stat: {
    flex: 1,
    gap: 1,
    paddingVertical: 11,
    paddingHorizontal: 12,
    borderRadius: 14,
    backgroundColor: colors.surface,
    borderWidth: 1,
    borderColor: colors.line,
  },
  value: { fontSize: 19, lineHeight: 24, fontWeight: '700' },
});
