import { useMemo, useState } from 'react';
import { FlatList, View, useWindowDimensions } from 'react-native';
import { useStartChat } from '../../assistant/model/useStartChat';
import { useStore } from '../../../shared/state/store';
import { Button } from '../../../shared/ui/Button';
import { Header } from '../../../shared/ui/Header';
import { Chips } from '../../../shared/ui/Chips';
import { Feedback } from '../../../shared/ui/Feedback';
import { layout } from '../../../shared/theme/tokens';
import { selectOutfits, type OutfitSort } from '../model/selectOutfits';
import { OutfitCard } from '../components/OutfitCard';
import { ConfirmDialog } from '../../../shared/ui/ConfirmDialog';
import { useServerAction } from '../../../shared/state/useServerAction';
import { deleteOutfit } from '../services/outfitActions';

export function OutfitsScreen() {
  const outfits = useStore('outfits');
  const [sort, setSort] = useState<OutfitSort | 'favorites'>('newest');
  const [deleting, setDeleting] = useState<string | null>(null);
  const { run, busy } = useServerAction();
  const { start, busy: startingChat } = useStartChat();
  const wide = useWindowDimensions().width >= layout.wide;
  const sorted = useMemo(
    () => sort === 'favorites'
      ? selectOutfits(outfits.filter((outfit) => outfit.favorite), 'newest')
      : selectOutfits(outfits, sort),
    [outfits, sort],
  );
  return (
    <>
      <FlatList
        data={sorted}
        keyExtractor={(outfit) => outfit.id}
        renderItem={({ item }) => <OutfitCard outfit={item} onDelete={() => setDeleting(item.id)} />}
        ItemSeparatorComponent={() => <View style={{ height: 20 }} />}
        initialNumToRender={5}
        contentContainerStyle={{
          paddingHorizontal: wide ? 40 : 20,
          paddingBottom: 36,
          width: '100%',
          maxWidth: 960,
          alignSelf: 'center',
          flexGrow: 1,
        }}
        ListHeaderComponent={
          <>
            <Header
              title="Kombinlerim"
              subtitle="Kaydettiğin eşleşmeler, tek bir yerde."
              action={{
                icon: 'plus',
                label: 'Yeni kombin oluştur',
                onPress: start,
              }}
            />
            <View style={{ gap: 16, marginBottom: 20 }}>
              <Chips
                value={sort}
                onChange={setSort}
                options={[
                  { value: 'newest', label: 'En yeni' },
                  { value: 'oldest', label: 'En eski' },
                  { value: 'rating', label: 'En yüksek puan' },
                  { value: 'favorites', label: 'Favoriler' },
                ]}
              />
              <Button
                label="Yeni kombin oluştur"
                icon="plus"
                onPress={start}
                disabled={startingChat}
                style={{ alignSelf: 'flex-start' }}
              />
            </View>
          </>
        }
        ListEmptyComponent={
          <Feedback
            icon="grid"
            title={sort === 'favorites' ? 'Henüz favori kombinin yok' : 'Henüz kayıtlı kombin yok'}
            description="İlk kombinini GardıropAI’den iste."
            action={{ label: 'Kombin oluştur', onPress: start }}
          />
        }
      />
      <ConfirmDialog
        visible={deleting !== null}
        busy={busy}
        title="Kombin silinsin mi?"
        description="Geçmişteki bu kombin kaldırılır. Kıyafetlerin gardıropta kalır."
        onCancel={() => setDeleting(null)}
        onConfirm={() => {
          if (deleting) void run(() => deleteOutfit(deleting), () => setDeleting(null));
        }}
      />
    </>
  );
}
