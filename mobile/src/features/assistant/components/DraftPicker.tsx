import { View } from 'react-native';
import { useStore } from '../../../shared/state/store';
import { Button } from '../../../shared/ui/Button';
import { Text } from '../../../shared/ui/Text';
import { SuggestionItem } from './SuggestionItem';
import type { Clothing } from '../../wardrobe/model/types';
import type { DraftItem } from '../model/chat';
import { togglePiece, toggleLock } from '../model/chat';

type Props = {
  choices: Clothing[];
  items: DraftItem[];
  busy: boolean;
  onChange: (items: DraftItem[]) => void;
};
export function DraftPicker({ choices, items, busy, onChange }: Props) {
  const wardrobe = useStore('clothes');
  const options = new Map(choices.map((item) => [Number(item.id), item]));
  return (
    <View style={{ gap: 12 }}>
      {items.map(({ clothingItemId: id, locked }) => {
        const clean = options.get(id);
        const item = clean ?? wardrobe.find((piece) => piece.id === String(id));
        const name = item?.name ?? `Parça #${id}`;
        return (
          <View key={id} style={{ gap: 6 }}>
            <SuggestionItem
              item={item}
              name={name}
              pinned={locked}
              unavailable={!clean}
              disabled={busy}
              onTogglePin={() => onChange(toggleLock(items, id))}
            />
            <View style={{ alignItems: 'flex-end' }}>
              <Button
                label="Çıkar"
                accessibilityLabel={`${name}: Çıkar`}
                variant="ghost"
                disabled={busy || locked}
                onPress={() => onChange(togglePiece(items, id))}
              />
            </View>
          </View>
        );
      })}
      <Text variant="strong">Temiz gardıroptan ekle</Text>
      {choices
        .filter((c) => !items.some((i) => i.clothingItemId === Number(c.id)))
        .map((c) => (
          <Button
            key={c.id}
            label={c.name}
            icon="plus"
            variant="secondary"
            disabled={busy}
            onPress={() => onChange(togglePiece(items, Number(c.id)))}
          />
        ))}
      {!choices.length && <Text muted>Gardırobunda seçilebilecek temiz parça yok.</Text>}
    </View>
  );
}
