import { useMemo, useState } from 'react';
import { router } from 'expo-router';
import { refresh, useStore } from '../../../shared/state/store';
import { setFavorite } from '../../../shared/state/actions';
import { useServerAction } from '../../../shared/state/useServerAction';
import { Feedback } from '../../../shared/ui/Feedback';
import { categories } from '../model/types';
import { selectClothingItems } from '../model/selectClothingItems';
import { defaultWardrobeFilters } from '../model/wardrobeFilters';
import { WardrobeList } from '../components/WardrobeList';
import { WardrobeOverview } from '../components/WardrobeOverview';
import { WardrobeToolbar } from '../components/WardrobeToolbar';

function openClothing(id: string) {
  router.push(`/item/${id}`);
}

export function WardrobeScreen() {
  const [refreshing, setRefreshing] = useState(false);
  const error = useStore('errors').clothes;
  const clothes = useStore('clothes');
  const outfitsLoaded = useStore('loaded').outfits;
  const outfits = useStore('outfits');
  const [filter, setFilter] = useState(defaultWardrobeFilters);
  const [showFilters, setShowFilters] = useState(false);
  const { busy, run } = useServerAction();

  // Kartlar sunucu kaydının yalnızca ekranda kullanılan alanlarını görür.
  const cards = useMemo(() => clothes.map((item) => ({
    id: item.id,
    name: item.name,
    imageUri: item.image,
    categoryLabel: categories[item.category],
    colorLabel: item.color,
    status: item.status,
    favorite: item.favorite,
  })), [clothes]);
  const visible = useMemo(() => selectClothingItems(cards, filter), [cards, filter]);

  return (
    <WardrobeList
      items={visible}
      onOpen={openClothing}
      onToggleFavorite={(id) => {
        const item = clothes.find((piece) => piece.id === id);
        if (item) void run(() => setFavorite(item));
      }}
      favoriteBusy={busy}
      refreshing={refreshing}
      onRefresh={() => {
        setRefreshing(true);
        void refresh('clothes', true).finally(() => setRefreshing(false));
      }}
      header={
        <>
          <WardrobeOverview
            total={clothes.length}
            ready={clothes.filter((item) => item.status === 'TEMIZ').length}
            outfits={outfitsLoaded ? outfits.length : null}
          />
          <WardrobeToolbar
            filter={filter}
            onChange={setFilter}
            count={visible.length}
            showFilters={showFilters}
            onToggleFilters={() => setShowFilters((value) => !value)}
          />
        </>
      }
      emptyState={error ? undefined : (
        <Feedback
          title={clothes.length ? 'Bu aramada parça yok' : 'Gardırobun boş'}
          description={clothes.length
            ? 'Aramanı veya filtrelerini değiştirmeyi dene.'
            : 'Kıyafet ekleyerek kendi dijital gardırobunu oluştur.'}
          action={{
            label: clothes.length ? 'Filtreleri temizle' : 'Kıyafet ekle',
            onPress: () => (clothes.length ? setFilter(defaultWardrobeFilters) : router.push('/add')),
          }}
        />
      )}
    />
  );
}
