import { Pressable, StyleSheet, View } from 'react-native';
import { Text } from '../../../shared/ui/Text';
import { Icon } from '../../../shared/ui/Icon';
import { formatOutfitDate } from '../../outfits/model/outfitDate';
import { chatColors } from '../model/chatTheme';
import type { ChatSummary } from '../model/chat';

// Liste özeti backend'den başlık ve oluşturulma tarihiyle gelir.
export function ConversationRow({
  conversation, onOpen,
}: {
  conversation: ChatSummary;
  onOpen: (id: number) => void;
}) {
  const date = formatOutfitDate(conversation.createdAt);
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={`Sohbet ${conversation.id}, ${conversation.title}, ${date}`}
      onPress={() => onOpen(conversation.id)}
      style={({ pressed }) => [styles.row, pressed && styles.pressed]}
    >
      <View style={styles.icon}>
        <Icon name="chat" size={19} color={chatColors.brand} />
      </View>
      <View style={styles.details}>
        <Text variant="strong" numberOfLines={2}>{conversation.title}</Text>
        <Text variant="caption" style={styles.date}>{date}</Text>
      </View>
      <Icon name="arrow" size={16} color={chatColors.brand} />
    </Pressable>
  );
}

const styles = StyleSheet.create({
  row: {
    flexDirection: 'row', alignItems: 'center', gap: 12, paddingHorizontal: 4, paddingVertical: 10,
    borderColor: chatColors.border, borderBottomWidth: StyleSheet.hairlineWidth, minHeight: 64,
  },
  icon: {
    width: 38, height: 38, borderRadius: 12, backgroundColor: chatColors.tint,
    alignItems: 'center', justifyContent: 'center',
  },
  details: { flex: 1, minWidth: 0, gap: 2 },
  date: { color: chatColors.secondary },
  pressed: { opacity: 0.72 },
});
