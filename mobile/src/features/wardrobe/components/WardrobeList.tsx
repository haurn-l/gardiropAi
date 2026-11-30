import type { ReactElement } from 'react';
import { FlatList, StyleSheet, View, useWindowDimensions } from 'react-native';
import { layout, space } from '../../../shared/theme/tokens';
import type { ClothingCardItem, ClothingCardProps } from '../model/clothingCard.types';
import { ClothingCard } from './ClothingCard';

type Props = Omit<ClothingCardProps, 'item'> & {
  items: readonly ClothingCardItem[];
  header: ReactElement;
  emptyState?: ReactElement;
  refreshing: boolean;
  onRefresh: () => void;
};

export function WardrobeList({
  items, onOpen, onToggleFavorite, favoriteBusy, header, emptyState, refreshing, onRefresh,
}: Props) {
  const { width } = useWindowDimensions();
  const columns = width >= 1350 ? 4 : width >= 700 ? 3 : 2;
  const padding = width >= layout.wide ? 40 : 20;

  return (
    <FlatList
      key={columns}
      data={items}
      numColumns={columns}
      keyExtractor={(item) => item.id}
      keyboardShouldPersistTaps="handled"
      contentContainerStyle={[styles.content, { paddingHorizontal: padding }]}
      columnWrapperStyle={styles.row}
      ListHeaderComponent={header}
      ListEmptyComponent={emptyState}
      onRefresh={onRefresh}
      refreshing={refreshing}
      initialNumToRender={8}
      maxToRenderPerBatch={8}
      windowSize={5}
      renderItem={({ item }) => (
        <View style={[styles.column, { width: `${100 / columns}%` }]}>
          <ClothingCard
            item={item}
            onOpen={onOpen}
            onToggleFavorite={onToggleFavorite}
            favoriteBusy={favoriteBusy}
          />
        </View>
      )}
    />
  );
}

const styles = StyleSheet.create({
  content: { width: '100%', maxWidth: layout.content, alignSelf: 'center', paddingBottom: 26 },
  row: { marginHorizontal: -space.sm / 2, alignItems: 'stretch', marginBottom: space.md },
  column: { paddingHorizontal: space.sm / 2 },
});
