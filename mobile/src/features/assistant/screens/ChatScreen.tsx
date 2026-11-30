import { useCallback, useMemo, useState } from 'react';
import { Keyboard } from 'react-native';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { ChatSurface } from '../components/ChatSurface';
import { DraftEditor } from '../components/DraftEditor';
import { refresh } from '../../../shared/state/store';
import { useServerAction } from '../../../shared/state/useServerAction';
import { useChatResource } from '../model/useChatResource';
import { useModelReply } from '../model/useModelReply';
import { useChatSend } from '../model/useChatSend';
import { getOutfitCards, getReplySnapshot, outfitFromIds } from '../model/outfitHistory';
import { confirmDraft, loadChat } from '../services/chatApi';

export function ChatScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <Conversation key={id} id={Number(id)} />;
}

function Conversation({ id }: { id: number }) {
  const router = useRouter();
  const read = useCallback(() => loadChat(id), [id]);
  const { data, error, update, reload } = useChatResource(read);
  const [draftOpen, setDraftOpen] = useState(false);
  const { animatedReply, weather, receive } = useModelReply();
  const { busy: confirming, run: confirm } = useServerAction();
  const cards = useMemo(() => data && getOutfitCards(data.chat, data.outfitHistory, data.wardrobe), [data]);
  const { send, pending, working, ready, error: sendError, retry, retryAvailable } = useChatSend(
    id, data?.chat.draft.version, (turn, content) => {
      const entry = getReplySnapshot(turn, content);
      const available = new Map(data?.wardrobe.map((item) => [Number(item.id), item]));
      receive(turn, entry && outfitFromIds(entry.snapshot.itemIds, available));
      update((current) => ({
        ...current, chat: turn.chat,
        outfitHistory: entry ? { ...current.outfitHistory, [entry.messageId]: entry.snapshot } : current.outfitHistory,
      }));
      if (entry?.snapshot.itemIds.some((itemId) => !available.has(itemId))) void reload();
    }, reload,
  );
  const messages = (cards?.messages ?? []).map((message) => animatedReply?.id === message.id ? animatedReply : message);

  function saveOutfit() {
    const draft = data?.chat.draft;
    if (!draft?.items.length || draft.savedCombineId || pending || confirming) return;
    void confirm(async () => {
      try {
        const saved = await confirmDraft(id, draft.version);
        void refresh('outfits', true);
        return saved;
      } catch (error) {
        reload();
        throw error;
      }
    }, ({ combineId }) => {
      update((current) => current.chat.draft.version === draft.version
        ? { ...current, chat: { ...current.chat, draft: { ...current.chat.draft, savedCombineId: combineId } } }
        : current);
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
        activeOutfit={cards?.activeMessageId === undefined ? undefined : {
          messageId: cards.activeMessageId, saved: !!data?.chat.draft.savedCombineId,
          disabled: confirming || !!pending || !!animatedReply, onSave: saveOutfit,
        }}
        status={working ? 'thinking' : undefined}
        weather={weather}
        sendBlocked={!ready || !!pending || confirming}
        onRetrySend={retryAvailable ? retry : undefined}
        draftCount={data?.chat.draft.items.length}
        onDraft={data && !pending && !confirming ? openDraft : undefined}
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
          confirming={confirming}
          onConfirm={saveOutfit}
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
