import { useMemo, useState } from 'react';
import { FlatList, Pressable, StyleSheet, TextInput, View } from 'react-native';
import { useRouter } from 'expo-router';
import { Text } from '../../../shared/ui/Text';
import { Icon } from '../../../shared/ui/Icon';
import { Feedback } from '../../../shared/ui/Feedback';
import { useServerAction } from '../../../shared/state/useServerAction';
import { useChatResource } from '../model/useChatResource';
import { chatColors, chatWidth } from '../model/chatTheme';
import { useChatHeading } from '../model/chatAssets';
import { chatDemoEnabled } from '../model/demoChat';
import { listChats, startChat } from '../services/chatApi';
import { ConversationRow } from '../components/ConversationRow';
import { sortConversationsByCreated } from '../model/chatHelpers';
import { AssistantMark } from '../components/AssistantMark';

export function ConversationsScreen() {
  const router = useRouter();
  const { data, error, reload } = useChatResource(listChats);
  const { busy, run } = useServerAction();
  const heading = useChatHeading();
  const [query, setQuery] = useState('');
  const cleaned = query.trim().toLocaleLowerCase('tr-TR');
  const ordered = useMemo(() => sortConversationsByCreated(data ?? []), [data]);
  const visible = useMemo(
    () => ordered.filter(({ title }) => title.toLocaleLowerCase('tr-TR').includes(cleaned)),
    [ordered, cleaned],
  );

  return (
    <View style={styles.screen}>
      <FlatList
        contentContainerStyle={styles.content}
        data={visible}
        keyboardShouldPersistTaps="handled"
        keyExtractor={(chat) => String(chat.id)}
        ListHeaderComponent={
          <View style={styles.header}>
            <View style={styles.masthead}>
              <Text accessibilityRole="header" style={[styles.title, heading]}>Sohbetler</Text>
              <Pressable accessibilityRole="button" accessibilityLabel="Yeni sohbet başlat" disabled={busy}
                accessibilityState={{ disabled: busy, busy }}
                onPress={() => void run(startChat, (chat) => router.push(`/chat/${chat.id}`))}
                style={({ pressed }) => [styles.newChat, (pressed || busy) && styles.dim]}>
                <Icon name="plus" size={17} color="#FFFFFF" />
                <Text variant="label" style={styles.newText}>{busy ? 'Açılıyor…' : 'Yeni sohbet'}</Text>
              </Pressable>
            </View>
            {chatDemoEnabled && (
              <Pressable accessibilityRole="button" onPress={() => router.push('/chat/demo')}
                style={({ pressed }) => [styles.demo, pressed && styles.dim]}>
                <AssistantMark size={20} />
                <Text variant="strong" style={styles.demoText}>Demo sohbeti aç</Text>
                <Icon name="arrow" size={16} color={chatColors.brand} />
              </Pressable>
            )}
            {!!data?.length && (
              <View style={styles.search}>
                <Icon name="search" size={17} color={chatColors.secondary} />
                <TextInput accessibilityLabel="Sohbetlerde ara" value={query} onChangeText={setQuery}
                  placeholder="Sohbetlerde ara" placeholderTextColor={chatColors.secondary} style={styles.input} />
              </View>
            )}
            {!!error && <Feedback title={error} action={{ label: 'Tekrar dene', onPress: reload }} />}
          </View>
        }
        ListEmptyComponent={error ? undefined : (
          <Feedback icon="chat" loading={!data}
            title={!data ? 'Sohbetler yükleniyor' : cleaned ? 'Eşleşen sohbet yok' : 'Henüz sohbet yok'} />
        )}
        renderItem={({ item }) => (
          <ConversationRow conversation={item} onOpen={(id) => router.push(`/chat/${id}`)} />
        )}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: chatColors.canvas },
  content: {
    width: '100%', maxWidth: chatWidth, alignSelf: 'center', paddingHorizontal: 18,
    paddingVertical: 16, gap: 8, flexGrow: 1,
  },
  header: { gap: 10, marginBottom: 5 },
  masthead: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 },
  title: { color: chatColors.ink, fontSize: 34, lineHeight: 42, letterSpacing: -0.5, flexShrink: 1 },
  newChat: {
    flexDirection: 'row', alignItems: 'center', justifyContent: 'center',
    backgroundColor: chatColors.primary, borderRadius: 22, gap: 5,
    paddingVertical: 8, paddingHorizontal: 11, minHeight: 44, flexShrink: 0,
  },
  newText: { color: '#FFFFFF' },
  demo: {
    flexDirection: 'row', alignItems: 'center', gap: 9, minHeight: 47,
    borderRadius: 14, paddingHorizontal: 12, backgroundColor: chatColors.tint,
  },
  demoText: { color: chatColors.brand, flex: 1 },
  search: {
    flexDirection: 'row', alignItems: 'center', borderWidth: 1, borderColor: chatColors.border,
    borderRadius: 14, gap: 8, paddingHorizontal: 12, backgroundColor: chatColors.surface,
  },
  input: { flex: 1, minHeight: 46, color: chatColors.ink, fontSize: 15 },
  dim: { opacity: 0.72 },
});
