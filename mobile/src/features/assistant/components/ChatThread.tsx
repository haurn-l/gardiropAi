import { useEffect, useMemo, useRef, useState } from 'react';
import { FlatList, Pressable, StyleSheet, View } from 'react-native';
import { Icon } from '../../../shared/ui/Icon';
import type { ChatStatus as Status } from '../model/chat';
import { chatColors } from '../model/chatTheme';
import type { ActiveOutfitActions, ThreadMessage } from '../model/outfitReply';
import { useOutfitVotes } from '../model/useOutfitVotes';
import { ChatOutfitCard } from './ChatOutfitCard';
import { MessageBubble } from './MessageBubble';
import { ChatStatus } from './ChatStatus';
import { OutfitFeedback } from './OutfitFeedback';

type Props = {
  messages: ThreadMessage[];
  status?: Status;
  reduceMotion: boolean;
  sendCount: number;
  voteStorageKey?: string;
  activeOutfit?: ActiveOutfitActions;
};

const keepVisible = { minIndexForVisible: 0, autoscrollToTopThreshold: 72 };

export function ChatThread({ messages, status, reduceMotion, sendCount, voteStorageKey, activeOutfit }: Props) {
  const reversed = useMemo(() => [...messages].reverse(), [messages]);
  const list = useRef<FlatList<ThreadMessage>>(null);
  const lastSend = useRef(sendCount);
  const [away, setAway] = useState(false);
  const { votes, vote, failedId } = useOutfitVotes(voteStorageKey);

  useEffect(() => {
    if (lastSend.current === sendCount) return;
    lastSend.current = sendCount;
    list.current?.scrollToOffset({ offset: 0, animated: !reduceMotion });
  }, [sendCount, reduceMotion]);

  return (
    <View style={styles.thread}>
      <FlatList
        ref={list}
        data={reversed}
        inverted
        keyExtractor={(item) => String(item.id)}
        keyboardShouldPersistTaps="handled"
        keyboardDismissMode="on-drag"
        maintainVisibleContentPosition={keepVisible}
        scrollEventThrottle={32}
        onScroll={(e) => setAway(e.nativeEvent.contentOffset.y > 150)}
        contentContainerStyle={styles.content}
        ListHeaderComponent={status ? <ChatStatus status={status} reduceMotion={reduceMotion} /> : undefined}
        renderItem={({ item }) => {
          const animate = !!item.streaming && !reduceMotion;
          const actions = activeOutfit?.messageId === item.id ? activeOutfit : undefined;
          const choice = votes?.[item.id];
          return (
            <MessageBubble message={item} writing={item.streaming} animate={animate}
              outfit={item.outfit && <ChatOutfitCard outfit={item.outfit} animate={animate} />}
              feedback={item.outfit && !item.streaming && (!voteStorageKey || actions) && (
                <OutfitFeedback value={actions && choice === 'like' ? undefined : choice}
                  disabled={!votes || !!actions?.disabled} saveError={failedId === item.id}
                  saved={actions?.saved} onSave={actions?.onSave} onVote={(value) => vote(item.id, value)} />
              )} />
          );
        }}
      />
      {away && (
        <Pressable accessibilityRole="button" accessibilityLabel="Son mesaja git"
          style={styles.jump} onPress={() => list.current?.scrollToOffset({ offset: 0, animated: !reduceMotion })}>
          <Icon name="arrowDown" size={18} color={chatColors.brand} />
        </Pressable>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  thread: { flex: 1 },
  // Ters listede kısa sohbeti üstte tut, uzun geçmişte son mesajı liste başlangıcına sabitle.
  content: {
    flexGrow: 1, justifyContent: 'flex-end', gap: 18,
    paddingHorizontal: 18, paddingTop: 15, paddingBottom: 12,
  },
  jump: {
    position: 'absolute', bottom: 7, alignSelf: 'center', width: 44, height: 44, borderRadius: 22,
    backgroundColor: chatColors.surface, borderWidth: 1, borderColor: chatColors.border,
    alignItems: 'center', justifyContent: 'center',
  },
});
