import { View, Pressable, StyleSheet } from 'react-native';
import { router, usePathname } from 'expo-router';
import { Text } from '../ui/Text';
import { Icon } from '../ui/Icon';
import { Button } from '../ui/Button';
import { colors, fonts, layout } from '../theme/tokens';
import { navigationItems } from './items';

export function Sidebar() {
  const pathname = usePathname();
  return (
    <View style={styles.container}>
      <View style={styles.brand}>
        <Icon name="wardrobe" size={29} />
        <Text style={styles.logo}>
          Gardırop<Text style={styles.ai}> AI</Text>
        </Text>
      </View>
      <Text variant="label" muted style={styles.tagline}>
        Kişisel gardırobun
      </Text>
      <View style={styles.links}>
        {navigationItems.map((item) => {
          const active = pathname === item.route;
          return (
            <Pressable
              key={item.route}
              onPress={() => router.navigate(item.route)}
              accessibilityRole="tab"
              accessibilityState={{ selected: active }}
              style={[styles.link, active && styles.selected]}
            >
              <Icon name={item.icon} size={20} />
              <Text style={{ fontFamily: active ? fonts.bold : fonts.regular }}>{item.label}</Text>
              {active && <View style={styles.dot} />}
            </Pressable>
          );
        })}
      </View>
      <Button label="Kıyafet ekle" icon="plus" onPress={() => router.push('/add')} />
      <View style={styles.footer}>
        <Icon name="leaf" size={24} />
        <Text variant="heading">Gardırobun yanında.</Text>
        <Text variant="caption" muted>
          Parçalarını düzenle, kombinlerini kaydet.
        </Text>
      </View>
    </View>
  );
}
const styles = StyleSheet.create({
  container: {
    width: layout.sidebar,
    borderRightWidth: 1,
    borderColor: colors.line,
    backgroundColor: colors.surface,
    padding: 24,
    paddingTop: 35,
  },
  brand: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  logo: { fontFamily: fonts.bold, fontSize: 26, lineHeight: 32, fontWeight: '700' },
  ai: { fontSize: 22, color: colors.muted },
  tagline: { fontSize: 11, marginLeft: 37, letterSpacing: 0, marginTop: 5 },
  links: { marginTop: 55, marginBottom: 28, gap: 8 },
  link: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    minHeight: 50,
    paddingHorizontal: 12,
    borderRadius: 12,
  },
  selected: { backgroundColor: colors.accent },
  dot: { height: 5, width: 5, borderRadius: 5, backgroundColor: colors.primary },
  footer: { marginTop: 'auto', gap: 12, paddingTop: 36 },
});
