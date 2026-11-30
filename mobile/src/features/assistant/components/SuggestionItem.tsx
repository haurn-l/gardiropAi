import { Pressable, StyleSheet, View } from 'react-native';
import { colors, radius, space } from '../../../shared/theme/tokens';
import { Text } from '../../../shared/ui/Text';
import { GarmentImage } from '../../wardrobe/components/GarmentImage';
import { StatusBadge } from '../../wardrobe/components/StatusBadge';
import { categories, seasons, type Clothing } from '../../wardrobe/model/types';

type Props = {
  item?: Clothing;
  name: string;
  pinned: boolean;
  unavailable: boolean;
  disabled?: boolean;
  onTogglePin: () => void;
};

/** Taslaktaki parçanın kilidini gösterir ve değişikliği üst ekrana iletir. */
export function SuggestionItem({ item, name, pinned, unavailable, disabled = false, onTogglePin }: Props) {
  const meta = item ? [categories[item.category], item.color, seasons[item.season]].join(' · ') : null;
  return (
    <View style={[styles.card, pinned && styles.cardPinned]}>
      {item && <GarmentImage image={item.image} label={name} style={styles.thumb} />}

      <View style={styles.body}>
        <Text variant="label" style={styles.name}>
          {name}
        </Text>
        {!!meta && <Text variant="caption" muted style={styles.meta}>{meta}</Text>}
        {item && <StatusBadge status={item.status} />}
        {unavailable && <Text variant="caption" muted>Temiz listesinde yok</Text>}
      </View>

      <Pressable
        disabled={disabled}
        accessibilityRole="button"
        accessibilityLabel={
          pinned ? `${name}: Kilidi aç` : `${name}: Kilitle`
        }
        accessibilityState={{ selected: pinned, disabled }}
        onPress={onTogglePin}
        style={({ pressed }) => [
          styles.pinButton,
          pinned && styles.pinButtonActive,
          disabled && styles.disabled,
          pressed && !disabled && styles.pressed,
        ]}
      >
        <Text
          variant="caption"
          style={[styles.pinLabel, pinned && styles.pinLabelActive]}
        >
          {pinned ? 'Kilidi aç' : 'Kilitle'}
        </Text>
      </Pressable>
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: space.sm,
    padding: space.sm,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.line,
    backgroundColor: colors.background,
  },
  cardPinned: {
    borderColor: colors.primary,
    backgroundColor: colors.accent,
  },
  thumb: { width: 50, height: 62, borderRadius: radius.sm, flexShrink: 0 },
  body: { flex: 1, minWidth: 0, gap: space.xs },
  name: { flexShrink: 1 },
  meta: { flexShrink: 1 },
  pinButton: {
    minWidth: 48,
    minHeight: 48,
    paddingHorizontal: space.sm,
    borderRadius: radius.sm,
    borderWidth: 1,
    borderColor: colors.line,
    backgroundColor: colors.surface,
    alignItems: 'center',
    justifyContent: 'center',
  },
  pinButtonActive: {
    borderColor: colors.primary,
    backgroundColor: colors.primary,
  },
  pinLabel: { color: colors.ink, fontWeight: '600' },
  pinLabelActive: { color: colors.onPrimary },
  disabled: { opacity: 0.5 },
  pressed: { opacity: 0.8 },
});
