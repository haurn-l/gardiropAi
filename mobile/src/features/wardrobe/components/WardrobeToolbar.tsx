import { View, ScrollView, TextInput, StyleSheet } from 'react-native';
import { colors, fonts, space } from '../../../shared/theme/tokens';
import { Text } from '../../../shared/ui/Text';
import { Icon } from '../../../shared/ui/Icon';
import { IconButton } from '../../../shared/ui/IconButton';
import { categories, statuses, type ItemStatus } from '../model/types';
import type { WardrobeFilters } from '../model/wardrobeFilters';
import { FilterChip } from './FilterChip';

const categoryOptions = Object.values(categories);
const statusOptions = Object.entries(statuses) as [ItemStatus, string][];

export function WardrobeToolbar({
  filter, onChange, count, showFilters, onToggleFilters,
}: {
  filter: WardrobeFilters;
  onChange: (filter: WardrobeFilters) => void;
  count: number;
  showFilters: boolean;
  onToggleFilters: () => void;
}) {
  const update = (patch: Partial<WardrobeFilters>) => onChange({ ...filter, ...patch });
  return (
    <View style={styles.container}>
      <View style={styles.row}>
        <View style={styles.row}>
          <Text variant="heading">Parçalarım</Text>
          <Text variant="caption" muted>{count} parça</Text>
        </View>
        <IconButton icon="filter" label="Filtreleri göster" active={showFilters} onPress={onToggleFilters} />
      </View>
      <View style={styles.search}>
        <Icon name="search" size={18} color={colors.muted} />
        <TextInput
          accessibilityLabel="Gardırobunda ara"
          placeholder="Kıyafet veya renk ara"
          placeholderTextColor={colors.muted}
          value={filter.query}
          onChangeText={(query) => update({ query })}
          style={styles.input}
          returnKeyType="search"
        />
        {!!filter.query && (
          <IconButton icon="close" label="Aramayı temizle" onPress={() => update({ query: '' })} />
        )}
      </View>
      <ScrollView
        horizontal
        keyboardShouldPersistTaps="handled"
        showsHorizontalScrollIndicator={false}
        contentContainerStyle={styles.categoryRow}
      >
        <FilterChip label="Tüm parçalar" selected={filter.category === null}
          onPress={() => update({ category: null })} />
        {categoryOptions.map((category) => (
          <FilterChip key={category} label={category} selected={filter.category === category}
            onPress={() => update({ category: filter.category === category ? null : category })} />
        ))}
      </ScrollView>
      {showFilters && (
        <View style={styles.statusRow}>
          <FilterChip label="Tüm durumlar" selected={filter.status === null}
            onPress={() => update({ status: null })} />
          {statusOptions.map(([status, label]) => (
            <FilterChip key={status} label={label} selected={filter.status === status}
              onPress={() => update({ status: filter.status === status ? null : status })} />
          ))}
          <FilterChip label="Favorilerim" icon="heart" selected={filter.favoritesOnly}
            onPress={() => update({ favoritesOnly: !filter.favoritesOnly })} />
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { gap: 12, marginTop: 20, marginBottom: 16 },
  row: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 12 },
  categoryRow: { gap: space.sm, paddingBottom: 4 },
  statusRow: { flexDirection: 'row', flexWrap: 'wrap', gap: space.sm },
  search: {
    flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: colors.surface,
    borderWidth: 1, borderColor: colors.line, borderRadius: 12, paddingHorizontal: 14, minHeight: 48,
  },
  input: { flex: 1, minWidth: 0, fontFamily: fonts.regular, fontSize: 14, color: colors.ink, paddingVertical: 14 },
});
