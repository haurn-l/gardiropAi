import { View, StyleSheet, ActivityIndicator } from 'react-native';
import { colors } from '../theme/tokens';
import { Text } from './Text';
import { Icon, type IconName } from './Icon';
import { Button } from './Button';

export function Feedback({
  title,
  description,
  icon = 'wardrobe',
  action,
  loading,
}: {
  title: string;
  description?: string;
  icon?: IconName;
  loading?: boolean;
  action?: { label: string; onPress: () => void };
}) {
  return (
    <View style={styles.container}>
      <View style={styles.icon}>
        {loading ? <ActivityIndicator color={colors.primary} /> : <Icon name={icon} size={30} />}
      </View>
      <Text variant="heading" style={{ fontSize: 20, lineHeight: 26, textAlign: 'center' }}>
        {title}
      </Text>
      {description && (
        <Text muted style={styles.description}>
          {description}
        </Text>
      )}
      {action && <Button {...action} variant="secondary" />}
    </View>
  );
}
const styles = StyleSheet.create({
  container: { padding: 32, gap: 14, alignItems: 'center', justifyContent: 'center', flex: 1 },
  icon: {
    backgroundColor: colors.soft,
    borderRadius: 18,
    width: 56,
    height: 56,
    alignItems: 'center',
    justifyContent: 'center',
  },
  description: { textAlign: 'center', maxWidth: 340 },
});
