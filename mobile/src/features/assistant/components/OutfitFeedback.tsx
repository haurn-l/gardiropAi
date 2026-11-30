import { Pressable, StyleSheet, View } from 'react-native';
import { Icon } from '../../../shared/ui/Icon';
import { Text } from '../../../shared/ui/Text';
import { chatColors } from '../model/chatTheme';
import type { OutfitVote } from '../model/outfitVote';

const choices = [
  { value: 'like', icon: 'thumbUp', label: 'Beğendim', accessibilityLabel: 'Kombini beğen' },
  { value: 'dislike', icon: 'thumbDown', label: 'Beğenmedim', accessibilityLabel: 'Kombini beğenme' },
] as const;

export function OutfitFeedback({
  value, onVote, disabled, saveError, saved, onSave,
}: {
  value?: OutfitVote;
  onVote: (vote: OutfitVote) => void;
  disabled: boolean;
  saveError: boolean;
  saved?: boolean;
  onSave?: () => void;
}) {
  if (saved) return <Text variant="label" style={styles.selectedLabel}>Kombinlerim’e kaydedildi.</Text>;
  return (
    <View style={styles.feedback}>
      <View style={styles.actions}>
        {choices.map((choice) => {
          const selected = value === choice.value;
          const save = choice.value === 'like' ? onSave : undefined;
          const label = save ? 'Beğen ve kaydet' : choice.label;
          return (
            <Pressable key={choice.value} accessibilityRole="button" accessibilityLabel={save ? label : choice.accessibilityLabel}
              accessibilityState={{ selected, disabled }} disabled={disabled}
              onPress={save ?? (() => onVote(choice.value))}
              style={({ pressed }) => [styles.button, selected && styles.selected, pressed && styles.pressed]}>
              <Icon name={choice.icon} size={17} color={selected ? chatColors.brand : chatColors.secondary} />
              <Text variant="label" style={selected ? styles.selectedLabel : styles.label}>{label}</Text>
            </Pressable>
          );
        })}
      </View>
      {saveError && <Text accessibilityRole="alert" variant="caption" style={styles.selectedLabel}>Oy cihazda kaydedilemedi.</Text>}
    </View>
  );
}

const styles = StyleSheet.create({
  feedback: { gap: 5 },
  actions: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 8 },
  button: {
    flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6,
    minHeight: 44, paddingHorizontal: 11, paddingVertical: 7, borderWidth: 1,
    borderColor: chatColors.border, borderRadius: 13, backgroundColor: chatColors.surface,
  },
  label: { color: chatColors.secondary },
  selected: { borderColor: '#C58262', backgroundColor: chatColors.tint },
  selectedLabel: { color: chatColors.brand },
  pressed: { opacity: 0.73 },
});
