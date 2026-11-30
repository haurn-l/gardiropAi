import { Tabs } from 'expo-router';
import { View, useWindowDimensions } from 'react-native';
import { colors, layout } from '../../shared/theme/tokens';
import { Sidebar } from '../../shared/navigation/Sidebar';
import { BottomNavigation } from '../../shared/navigation/BottomNavigation';

export default function TabLayout() {
  const wide = useWindowDimensions().width >= layout.wide;
  return (
    <View style={{ flex: 1, flexDirection: 'row' }}>
      {wide && <Sidebar />}
      <View style={{ flex: 1 }}>
        <Tabs
          tabBar={() => (wide ? null : <BottomNavigation />)}
          screenOptions={{
            headerShown: false,
            sceneStyle: { backgroundColor: colors.background },
            lazy: true,
          }}
        >
          <Tabs.Screen name="index" options={{ title: 'Gardırobum' }} />
          <Tabs.Screen name="outfits" options={{ title: 'Kombinlerim' }} />
          <Tabs.Screen name="conversations" options={{ title: 'Sohbetler' }} />
          {/* Profil avatardan açılır. Alt bardaki sekmeleri BottomNavigation belirler. */}
          <Tabs.Screen name="profile" options={{ title: 'Profil' }} />
        </Tabs>
      </View>
    </View>
  );
}
