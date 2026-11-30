import { router } from 'expo-router';
import { useStore } from '../../../shared/state/store';
import { Page } from '../../../shared/ui/Page';
import { Header } from '../../../shared/ui/Header';
import { Text } from '../../../shared/ui/Text';
import { Button } from '../../../shared/ui/Button';

export function ProfileScreen() {
  const { name, styles } = useStore('preferences');
  return (
    <Page style={{ maxWidth: 720 }}>
      <Header title="Profil" subtitle={name || undefined} />
      <Text variant="heading">Stil tercihlerin</Text>
      <Text muted>{styles.join(' · ') || 'Henüz bir stil seçilmedi.'}</Text>
      <Button label="Stil tercihlerini düzenle" onPress={() => router.push('/onboarding')} />
      <Button label="Sunucu bağlantısı" variant="secondary" onPress={() => router.push('/connection')} />
    </Page>
  );
}
