import type { ReactNode } from 'react';
import { Modal, Pressable, ScrollView, StyleSheet, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Icon } from '../../../shared/ui/Icon';
import { Text } from '../../../shared/ui/Text';
import { chatColors, chatWidth } from '../model/chatTheme';
import { useReducedMotion } from '../model/useReducedMotion';

export function ChatDraftPanel({
  open, close, children,
}: { open: boolean; close: () => void; children: ReactNode }) {
  const reduced = useReducedMotion();
  return (
    <Modal visible={open} animationType={reduced ? 'none' : 'slide'} onRequestClose={close}>
      <SafeAreaView style={styles.panel}>
        <View style={styles.heading}>
          <Text variant="heading" accessibilityRole="header" style={styles.title}>Kombin taslağı</Text>
          <Pressable accessibilityRole="button" accessibilityLabel="Taslağı kapat" onPress={close}
            style={({ pressed }) => [styles.close, pressed && styles.pressed]}>
            <Icon name="close" color={chatColors.ink} size={20} />
          </Pressable>
        </View>
        <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={styles.scroll}>
          {children}
        </ScrollView>
      </SafeAreaView>
    </Modal>
  );
}

const styles = StyleSheet.create({
  panel: { flex: 1, backgroundColor: chatColors.canvas },
  heading: {
    width: '100%', maxWidth: chatWidth, alignSelf: 'center', flexDirection: 'row',
    alignItems: 'center', justifyContent: 'space-between', gap: 12, padding: 16,
    borderBottomWidth: StyleSheet.hairlineWidth, borderColor: chatColors.border,
  },
  title: { flex: 1, color: chatColors.ink },
  close: {
    width: 44, height: 44, borderRadius: 14, borderWidth: 1, borderColor: chatColors.border,
    alignItems: 'center', justifyContent: 'center', backgroundColor: chatColors.surface,
  },
  pressed: { backgroundColor: chatColors.tint },
  scroll: { width: '100%', maxWidth: chatWidth, alignSelf: 'center', padding: 18, paddingBottom: 32 },
});
