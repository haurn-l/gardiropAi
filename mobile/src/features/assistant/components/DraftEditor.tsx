import { useState } from 'react';
import { View } from 'react-native';
import { Button } from '../../../shared/ui/Button';
import { Text } from '../../../shared/ui/Text';
import type { Clothing } from '../../wardrobe/model/types';
import type { ChatDraft, DraftItem } from '../model/chat';
import { DraftPicker } from './DraftPicker';
import { confirmDraft, saveDraft } from '../services/chatApi';
import { useServerAction } from '../../../shared/state/useServerAction';
import { ChatDraftPanel } from './ChatDraftPanel';

type Props = {
  id: number;
  draft: ChatDraft;
  choices: Clothing[];
  onSaved: (draft: ChatDraft) => void;
  reload: () => void;
  open: boolean;
  close: () => void;
  onOpenSaved: (combineId: number) => void;
};
export function DraftEditor({ id, draft, choices, onSaved, reload, open, close, onOpenSaved }: Props) {
  const [edit, setEdit] = useState<{ version: number; items: DraftItem[] } | null>(null);
  const { busy, run } = useServerAction();
  // Düzenleme hangi sürümde başladıysa PUT onunla gider; başka cihazın değişikliği ezilmez.
  const items = edit?.items ?? draft.items;
  const stale = edit !== null && edit.version !== draft.version;
  function persist() {
    if (!edit) return;
    void run(
      async () => {
        try {
          return await saveDraft(id, edit.version, edit.items);
        } catch (error) {
          reload();
          throw error;
        }
      },
      (saved) => {
        onSaved(saved);
        setEdit(null);
      },
    );
  }
  function confirm() {
    void run(
      async () => {
        try {
          return await confirmDraft(id, draft.version);
        } catch (error) {
          reload();
          throw error;
        }
      },
      ({ combineId }) => onSaved({ ...draft, savedCombineId: combineId }),
    );
  }
  return (
    <ChatDraftPanel open={open} close={() => { if (!busy) close(); }}>
      <View style={{ gap: 12 }}>
        <DraftPicker
          choices={choices}
          items={items}
          busy={busy}
          onChange={(next) => setEdit({ version: edit?.version ?? draft.version, items: next })}
        />
        {stale && (
          <Text accessibilityRole="alert">Taslak başka bir yerde güncellendi. Güncel taslağı aç.</Text>
        )}
        {edit && <Button label="Taslağı güncelle" disabled={busy || stale} onPress={persist} />}
        {edit && (
          <Button
            label={stale ? 'Güncel taslağı aç' : 'Değişiklikleri geri al'}
            variant="ghost"
            disabled={busy}
            onPress={() => setEdit(null)}
          />
        )}
        {!edit && draft.savedCombineId ? (
          <Button
            label={`Kombin ${draft.savedCombineId} · Kaydı aç`}
            icon="check"
            onPress={() => {
              if (draft.savedCombineId) onOpenSaved(draft.savedCombineId);
            }}
          />
        ) : (
          <Button label="Kombini Kaydet" disabled={busy || !!edit || !items.length} onPress={confirm} />
        )}
      </View>
    </ChatDraftPanel>
  );
}
