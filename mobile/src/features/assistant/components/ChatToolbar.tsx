import { Pressable, StyleSheet, View } from 'react-native';
import { Icon } from '../../../shared/ui/Icon';
import { Text } from '../../../shared/ui/Text';
import { chatColors, chatWidth } from '../model/chatTheme';
import { AssistantMark } from './AssistantMark';

type Props = {
  title?: string;
  draftCount?: number;
  onBack: () => void;
  onDraft?: () => void;
};

export function ChatToolbar({ title, draftCount, onBack, onDraft }: Props) {
  return (
    <View style={styles.bar}>
      <Pressable accessibilityRole="button" accessibilityLabel="Sohbetlere dön" onPress={onBack}
        style={({ pressed }) => [styles.button, pressed && styles.pressed]}>
        <Icon name="back" color={chatColors.ink} size={19} />
      </Pressable>
      <View style={styles.identity}>
        <AssistantMark size={30} />
        <View style={styles.titles}>
          <Text numberOfLines={1} style={styles.title}>GardıropAI</Text>
          {!!title && <Text variant="caption" numberOfLines={1} style={styles.subtitle}>{title}</Text>}
        </View>
      </View>
      {onDraft && (
        <Pressable accessibilityRole="button" accessibilityLabel="Kombin taslağını aç" onPress={onDraft}
          style={({ pressed }) => [styles.draft, pressed && styles.pressed]}>
          <Icon name="wardrobe" size={17} color={chatColors.brand} />
          <Text numberOfLines={1} variant="label" style={styles.draftText}>
            Taslak{draftCount ? ` · ${draftCount}` : ''}
          </Text>
        </Pressable>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  bar: {
    width: '100%', maxWidth: chatWidth, alignSelf: 'center', flexDirection: 'row', alignItems: 'center',
    columnGap: 10, paddingHorizontal: 16, paddingTop: 5, paddingBottom: 7, minHeight: 62,
  },
  button: {
    width: 44, height: 44, borderRadius: 22, alignItems: 'center', justifyContent: 'center',
  },
  identity: { flex: 1, flexDirection: 'row', gap: 8, alignItems: 'center' },
  titles: { flex: 1 },
  title: { color: chatColors.ink, fontSize: 15, lineHeight: 20, fontWeight: '700' },
  subtitle: { color: chatColors.secondary, lineHeight: 16 },
  draft: {
    minHeight: 44, flexDirection: 'row', gap: 6, alignItems: 'center', paddingHorizontal: 10,
    borderWidth: 1, borderColor: chatColors.border, borderRadius: 14,
    backgroundColor: chatColors.surface, maxWidth: '38%',
  },
  draftText: { color: chatColors.brand, flexShrink: 1 },
  pressed: { backgroundColor: chatColors.tint },
});
