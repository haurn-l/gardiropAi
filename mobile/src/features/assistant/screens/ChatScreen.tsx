import { useCallback, useState } from 'react';
import { Keyboard } from 'react-native';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { ChatSurface } from '../components/ChatSurface';
import { DraftEditor } from '../components/DraftEditor';
import { useStore } from '../../../shared/state/store';
import { useChatResource } from '../model/useChatResource';
import { useModelReply } from '../model/useModelReply';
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
  const wardrobe = useStore('clothes');
  const { replies, weather, receive } = useModelReply();
  const { send, pending, working, ready, error: sendError, retry, retryAvailable } = useChatSend(
    id, data?.chat.draft.version, (turn) => {
      receive(turn, [...wardrobe, ...(data?.choices ?? [])]);
      update((current) => ({ ...current, chat: turn.chat }));
    }, reload,
  );
  const messages = (data?.chat.messages ?? []).map((message) => replies[message.id] ?? message);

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
        status={working ? 'thinking' : undefined}
        weather={weather}
        sendBlocked={!ready || !!pending}
        onRetrySend={retryAvailable ? retry : undefined}
        draftCount={data?.chat.draft.items.length}
        onDraft={data && !pending ? openDraft : undefined}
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
