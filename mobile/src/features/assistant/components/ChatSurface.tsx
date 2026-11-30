import { useRef, useState } from 'react';
import { Keyboard, KeyboardAvoidingView, Platform, ScrollView, StyleSheet, View } from 'react-native';
import { SafeAreaView, useSafeAreaInsets } from 'react-native-safe-area-context';
import { Text } from '../../../shared/ui/Text';
import { Feedback } from '../../../shared/ui/Feedback';
import { validateChatPrompt } from '../model/chatHelpers';
import { chatColors, chatWidth } from '../model/chatTheme';
import { useReducedMotion } from '../model/useReducedMotion';
import type { ChatStatus, ChatWeather } from '../model/chat';
import type { ActiveOutfitActions, ThreadMessage } from '../model/outfitReply';
import { ChatComposer } from './ChatComposer';
import { ChatThread } from './ChatThread';
import { ChatToolbar } from './ChatToolbar';
import { ChatWelcome } from './ChatWelcome';

type Props = {
  title?: string;
  messages: ThreadMessage[];
  ready?: boolean;
  readError?: string;
  sendError?: string;
  status?: ChatStatus;
  weather?: ChatWeather | null;
  sendBlocked?: boolean;
  onRetrySend?: () => void;
  voteStorageKey?: string;
  activeOutfit?: ActiveOutfitActions;
  draftCount?: number;
  onDraft?: () => void;
  onBack: () => void;
  onReload?: () => void;
  onSend: (message: string) => boolean | Promise<boolean>;
};

export function ChatSurface({
  title, messages, ready = true, readError, sendError, status, draftCount, voteStorageKey, activeOutfit,
  weather, sendBlocked, onRetrySend, onBack, onReload, onDraft, onSend,
}: Props) {
  const [text, setText] = useState('');
  const [sendCount, setSendCount] = useState(0);
  const submitting = useRef(false);
  const reduceMotion = useReducedMotion();
  const { top } = useSafeAreaInsets();
  // Android klavye konumunu ekran koordinatlarıyla verir. Uygulama kabuğu sohbeti üst güvenli alanın altında başlatır.
  const keyboardVerticalOffset = Platform.OS === 'android' ? top : 0;
  const pending = !!status || !!messages.at(-1)?.streaming;

  async function send(value: string, fromComposer = true) {
    const prompt = validateChatPrompt(value);
    if (!prompt.ok || !ready || pending || sendBlocked || submitting.current) return;
    const message = prompt.text;
    submitting.current = true;
    if (fromComposer) setText('');
    setSendCount((count) => count + 1);
    if (!fromComposer) Keyboard.dismiss();
    try {
      if (!await onSend(message)) setText((draft) => draft ? `${message}\n${draft}` : message);
    } finally {
      submitting.current = false;
    }
  }

  return (
    <SafeAreaView edges={['bottom']} style={styles.screen}>
      <View style={styles.toolbar}>
        <ChatToolbar title={title} onBack={onBack} draftCount={draftCount} onDraft={onDraft} />
      </View>
      {weather && (
        <Text variant="caption" muted style={styles.weather}>
          {weather.source === 'DEMO' ? 'Demo hava durumu' : 'Hava durumu'}
          {` · ${weather.city} · ${weather.temperatureC}°C`}
        </Text>
      )}
      <KeyboardAvoidingView
        behavior={Platform.OS === 'ios' ? 'padding' : 'height'}
        keyboardVerticalOffset={keyboardVerticalOffset}
        style={styles.body}
      >
        <View style={styles.main}>
          {readError ? (
            <Feedback title={readError} action={onReload ? { label: 'Tekrar dene', onPress: onReload } : undefined} />
          ) : null}
          {!ready && !readError && <Feedback loading title="Sohbet yükleniyor" />}
          {ready && (messages.length ? (
            <ChatThread messages={messages} status={status} reduceMotion={reduceMotion} sendCount={sendCount}
              voteStorageKey={voteStorageKey} activeOutfit={activeOutfit} />
          ) : (
            <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={styles.empty}>
              <ChatWelcome onChoose={(prompt) => void send(prompt, false)} />
            </ScrollView>
          ))}
        </View>
        <ChatComposer text={text} changeText={setText} onSend={() => void send(text)}
          pending={pending} disabled={!ready || sendBlocked} error={sendError} onRetry={onRetrySend} />
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: chatColors.canvas },
  toolbar: { borderBottomWidth: StyleSheet.hairlineWidth, borderColor: chatColors.border },
  weather: { paddingVertical: 6, paddingHorizontal: 18, backgroundColor: chatColors.surface, textAlign: 'center' },
  body: { width: '100%', maxWidth: chatWidth, alignSelf: 'center', flex: 1 },
  main: { flex: 1 },
  empty: { flexGrow: 1, justifyContent: 'center', paddingHorizontal: 16 },
});
