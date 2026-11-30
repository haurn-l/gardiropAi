import { View, StyleSheet } from 'react-native';
import { colors } from '../../../shared/theme/tokens';
import { Text } from '../../../shared/ui/Text';
import { statuses, type ItemStatus } from '../model/types';

export function StatusBadge({ status }: { status: ItemStatus }) {
  const color = status === 'TEMIZ' ? colors.success : status === 'KIRLI' ? '#9B6A3B' : colors.muted;
  return (
    <View style={styles.badge}>
      <View style={[styles.dot, { backgroundColor: color }]} />
      <Text variant="caption" style={{ color, fontSize: 10 }}>
        {statuses[status]}
      </Text>
    </View>
  );
}
const styles = StyleSheet.create({
  badge: {
    flexDirection: 'row',
    gap: 5,
    alignItems: 'center',
    backgroundColor: '#FFFFFFED',
    borderRadius: 20,
    paddingHorizontal: 9,
    paddingVertical: 4,
    alignSelf: 'flex-start',
  },
  dot: { width: 5, height: 5, borderRadius: 3 },
});
