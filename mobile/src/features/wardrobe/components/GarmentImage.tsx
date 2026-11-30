import { useState } from 'react';
import { View, type StyleProp, type ViewStyle } from 'react-native';
import { Image } from 'expo-image';
import { Icon } from '../../../shared/ui/Icon';
import { colors } from '../../../shared/theme/tokens';

export function GarmentImage({
  image,
  label,
  style,
}: {
  image: string;
  label: string;
  style?: StyleProp<ViewStyle>;
}) {
  const [failedUri, setFailedUri] = useState<string | null>(null);
  return (
    <View style={[{ overflow: 'hidden', backgroundColor: colors.sand }, style]}>
      {!image || failedUri === image ? (
        <View style={{ flex: 1, alignItems: 'center', justifyContent: 'center' }}>
          <Icon name="shirt" size={36} />
        </View>
      ) : (
        <Image
          accessibilityLabel={label}
          source={{ uri: image }}
          style={{ width: '100%', height: '100%' }}
          contentFit="cover"
          cachePolicy="memory-disk"
          onError={() => setFailedUri(image)}
          recyclingKey={image}
        />
      )}
    </View>
  );
}
