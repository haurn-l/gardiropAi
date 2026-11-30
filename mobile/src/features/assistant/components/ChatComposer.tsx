import { useState } from 'react';
import { Pressable, StyleSheet, TextInput, View } from 'react-native';
import { Icon } from '../../../shared/ui/Icon';
import { Text } from '../../../shared/ui/Text';
import { fonts } from '../../../shared/theme/tokens';
import { MAX_CHAT_PROMPT_LENGTH } from '../model/chatHelpers';
import { chatColors } from '../model/chatTheme';

type Props = {
  text: string;
  changeText: (value: string) => void;
  onSend: () => void;
  pending?: boolean;
  disabled?: boolean;
  error?: string;
  onRetry?: () => void;
};

export function ChatComposer({ text, changeText, onSend, pending, disabled, error, onRetry }: Props) {
  const [focused, setFocused] = useState(false);
  const blocked = !!pending || !!disabled || !text.trim();

  return (
    <View style={styles.area}>
      {(!!error || onRetry) && (
        <View style={styles.error}>
          {!!error && <Text accessibilityRole="alert" style={styles.errorText}>{error}</Text>}
          {onRetry && (
            <Pressable accessibilityRole="button" onPress={onRetry} style={styles.retry}>
              <Text variant="label" style={styles.errorText}>Tekrar dene</Text>
            </Pressable>
          )}
        </View>
      )}
      <View style={[styles.composer, focused && styles.focused]}>
        <TextInput
          accessibilityLabel="Mesaj"
          accessibilityHint="GardıropAI'ye göndermek istediğin mesaj"
          placeholder="GardıropAI'ye yaz…"
          placeholderTextColor={chatColors.quiet}
          selectionColor={chatColors.primary}
          value={text}
          onChangeText={changeText}
          onFocus={() => setFocused(true)}
          onBlur={() => setFocused(false)}
          autoCapitalize="sentences"
          multiline
          editable={!disabled}
          maxLength={MAX_CHAT_PROMPT_LENGTH}
          style={styles.input}
        />
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Mesajı gönder"
          accessibilityState={{ disabled: blocked, busy: !!pending }}
          disabled={blocked}
          onPress={onSend}
          style={({ pressed }) => [styles.send, blocked && styles.blocked, pressed && styles.pressed]}>
          {pending ? (
            <View style={styles.busyDot} />
          ) : (
            <Icon name="arrowUp" size={20} color={blocked ? chatColors.quiet : '#FFF8F2'} />
          )}
        </Pressable>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  area: { paddingTop: 7, paddingBottom: 8, paddingHorizontal: 14, gap: 7 },
  composer: {
    flexDirection: 'row', alignItems: 'flex-end', gap: 7, padding: 6, paddingLeft: 15,
    borderRadius: 26, backgroundColor: chatColors.surface, borderWidth: 1, borderColor: '#E2D2C6',
    boxShadow: '0px 5px 18px rgba(62, 35, 24, 0.09)',
  },
  focused: { borderColor: '#BB7452', boxShadow: '0px 5px 20px rgba(107, 56, 31, 0.13)' },
  input: {
    flex: 1, minHeight: 44, maxHeight: 130, paddingVertical: 10, paddingHorizontal: 0,
    color: chatColors.ink, fontSize: 16, lineHeight: 24, fontFamily: fonts.regular,
  },
  send: {
    width: 44, height: 44, borderRadius: 18, backgroundColor: '#54352A',
    alignItems: 'center', justifyContent: 'center',
  },
  blocked: { backgroundColor: '#F2E7DB' },
  pressed: { opacity: 0.85, transform: [{ scale: 0.94 }] },
  busyDot: { width: 8, height: 8, borderRadius: 4, backgroundColor: chatColors.brand },
  error: {
    paddingHorizontal: 11, paddingVertical: 7, backgroundColor: chatColors.tint, borderRadius: 12,
  },
  errorText: { fontSize: 13, lineHeight: 19, color: chatColors.brand },
  retry: { minHeight: 44, justifyContent: 'center', alignSelf: 'flex-start' },
});
