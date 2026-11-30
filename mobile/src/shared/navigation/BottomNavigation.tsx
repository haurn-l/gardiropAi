import { useRouter, usePathname } from 'expo-router';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { BottomBar } from './BottomBar';
import { bottomTabs } from './bottomBar.items';
import type { BottomTabId } from './bottomBar.types';

const routes = { wardrobe: '/', outfits: '/outfits', conversations: '/conversations' } as const;

// Üretim bağlantısı: gerçek rota, saf alt barın kontrollü seçimine çevrilir.
export function BottomNavigation() {
  const router = useRouter();
  const pathname = usePathname();
  const insets = useSafeAreaInsets();
  const activeTab = bottomTabs.find((item) => routes[item.id] === pathname)?.id ?? null;
  const selectTab = (id: BottomTabId) => router.navigate(routes[id]);
  return (
    <BottomBar
      activeTab={activeTab}
      onSelectTab={selectTab}
      onAddPress={() => router.push('/add')}
      bottomInset={insets.bottom}
    />
  );
}
