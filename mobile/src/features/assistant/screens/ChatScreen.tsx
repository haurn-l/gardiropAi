import { useCallback, useState } from 'react';
import { Keyboard } from 'react-native';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { ChatSurface } from '../components/ChatSurface';
import { DraftEditor } from '../components/DraftEditor';
import type { ChatMessage } from '../model/chat';
import { useChatResource } from '../model/useChatResource';
import { useChatSend } from '../model/useChatSend';
import { loadChat } from '../services/chatApi';

export function ChatScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <Conversation key={id} id={Number(id)} />;
}

function Conversation({ id }: { id: number }) {
  const router = useRouter();
  const read = useCallback(() => loadChat(id), [id]);
  const { data, error, update, reload } = useChatResource(read);
  const [draftOpen, setDraftOpen] = useState(false);
  const { send, pending, error: sendError } = useChatSend(id, append);
  const messages = data?.chat.messages ?? [];

  function append(message: ChatMessage) {
    update((current) => {
      const { chat } = current;
      if (chat.messages.some((entry) => entry.id === message.id)) return current;
      return { ...current, chat: { ...chat, messages: [...chat.messages, message] } };
    });
  }

  function openDraft() {
    Keyboard.dismiss();
    setDraftOpen(true);
  }

  return (
    <>
      <ChatSurface
        title={data?.chat.title}
        messages={pending ? [...messages, pending] : messages}
        ready={!!data}
        readError={error}
        sendError={sendError}
        voteStorageKey={`gardiropai:chat:${id}:outfit-votes`}
        status={pending ? 'sending' : undefined}
        draftCount={data?.chat.draft.items.length}
        onDraft={data ? openDraft : undefined}
        onReload={reload}
        onBack={() => router.dismissTo('/conversations')}
        onSend={send}
      />
      {data && (
        <DraftEditor
          id={id}
          open={draftOpen}
          close={() => setDraftOpen(false)}
          draft={data.chat.draft}
          choices={data.choices}
          reload={reload}
          onSaved={(draft) => update((current) => ({ ...current, chat: { ...current.chat, draft } }))}
          onOpenSaved={(combineId) => {
            setDraftOpen(false);
            router.push(`/outfit/${combineId}`);
          }}
        />
      )}
    </>
  );
}
