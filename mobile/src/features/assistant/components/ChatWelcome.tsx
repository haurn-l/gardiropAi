import { Image } from 'expo-image';
import { Pressable, StyleSheet, useWindowDimensions, View } from 'react-native';
import { Text } from '../../../shared/ui/Text';
import { Icon, type IconName } from '../../../shared/ui/Icon';
import { studioCover, useChatHeading } from '../model/chatAssets';
import { chatColors } from '../model/chatTheme';

const prompts: { label: string; message: string; icon: IconName }[] = [
  { label: 'Günlük', message: 'Bugün için rahat bir kombin önerir misin?', icon: 'sun' },
  { label: 'Ofis', message: 'Ofise giderken ne giysem?', icon: 'wardrobe' },
  { label: 'Sade stil', message: 'Az parçalı, sade bir kombin önerir misin?', icon: 'leaf' },
];

export function ChatWelcome({ onChoose }: { onChoose: (message: string) => void }) {
  const heading = useChatHeading();
  const { width } = useWindowDimensions();
  const coverHeight = Math.max(174, Math.min(width - 32, 570) / 1.92);
  return (
    <View style={styles.welcome}>
      <View style={[styles.hero, { minHeight: coverHeight }]}>
        <Image source={studioCover} style={StyleSheet.absoluteFill} contentFit="cover"
          contentPosition="left center" accessible={false} />
        <View style={styles.heroText}>
          <Text accessibilityRole="header" style={[styles.heading, heading]}>Bugün ne{'\n'}giyelim?</Text>
        </View>
      </View>
      <Text style={styles.copy}>Günün planını anlat. Kombinini gardırobundaki parçalardan çıkaralım.</Text>
      <View style={styles.prompts}>
        {prompts.map(({ label, message, icon }) => (
          <Pressable key={label} accessibilityRole="button" accessibilityLabel={label}
            onPress={() => onChoose(message)}
            style={({ pressed }) => [styles.prompt, pressed && styles.pressed]}>
            <Icon name={icon} size={18} color={chatColors.brand} />
            <Text numberOfLines={2} variant="label" style={styles.promptText}>{label}</Text>
          </Pressable>
        ))}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  welcome: { width: '100%', maxWidth: 570, alignSelf: 'center', gap: 14, paddingVertical: 18 },
  hero: {
    width: '100%', justifyContent: 'center', borderRadius: 24,
    overflow: 'hidden', backgroundColor: '#EED6C5',
  },
  heroText: { maxWidth: '62%', paddingHorizontal: 18, paddingVertical: 14 },
  heading: { color: chatColors.ink, fontSize: 32, lineHeight: 36, letterSpacing: -0.5 },
  copy: { color: chatColors.secondary, fontSize: 15, lineHeight: 23, paddingHorizontal: 3, maxWidth: 350 },
  prompts: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  prompt: {
    flexBasis: '26%', flexGrow: 1, minWidth: 78, minHeight: 55, justifyContent: 'center',
    flexDirection: 'row', alignItems: 'center', gap: 6, borderWidth: 1, borderColor: chatColors.border,
    borderRadius: 15, padding: 7, backgroundColor: chatColors.surface,
  },
  promptText: { flexShrink: 1, color: chatColors.ink },
  pressed: { backgroundColor: chatColors.tint },
});
