import type { ReactNode } from 'react';
import { StyleSheet, View } from 'react-native';
import { Text } from '../../../shared/ui/Text';
import type { ChatMessage } from '../model/chat';
import { chatColors } from '../model/chatTheme';
import { AssistantMark } from './AssistantMark';
import { ReplyEntrance } from './ReplyEntrance';

type Props = {
  message: ChatMessage;
  outfit?: ReactNode;
  feedback?: ReactNode;
  writing?: boolean;
  animate?: boolean;
};

export function MessageBubble({ message, outfit, feedback, writing, animate = false }: Props) {
  if (message.senderRole === 'USER') {
    return (
      <View style={styles.own}>
        <Text selectable style={[styles.copy, styles.ownCopy]}>{message.content}</Text>
      </View>
    );
  }

  return (
    <View style={styles.reply}>
      <View style={styles.authorRow}>
        <AssistantMark size={28} />
        <Text variant="label" style={styles.author}>GardıropAI</Text>
      </View>
      {outfit}
      {!!message.content && (
        <ReplyEntrance animate={animate}>
          <View style={styles.bubble}>
            <Text selectable={!writing} style={styles.copy}>
              {message.content}
              {writing && <Text aria-hidden style={styles.cursor}> ▍</Text>}
            </Text>
          </View>
        </ReplyEntrance>
      )}
      {feedback}
    </View>
  );
}

const styles = StyleSheet.create({
  own: {
    alignSelf: 'flex-end', maxWidth: '84%', backgroundColor: '#54352A',
    borderRadius: 22, borderBottomRightRadius: 6, paddingHorizontal: 16, paddingVertical: 11,
  },
  ownCopy: { color: '#FFF7F0' },
  reply: { alignSelf: 'stretch', gap: 10 },
  authorRow: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  bubble: {
    alignSelf: 'flex-start', maxWidth: '100%', backgroundColor: chatColors.surface,
    borderWidth: 1, borderColor: chatColors.border, borderRadius: 20,
    borderTopLeftRadius: 6, paddingHorizontal: 14, paddingVertical: 11,
  },
  author: { color: chatColors.ink, fontWeight: '700', paddingLeft: 2 },
  copy: { color: chatColors.ink, fontSize: 16, lineHeight: 24 },
  cursor: { color: chatColors.brand },
});
