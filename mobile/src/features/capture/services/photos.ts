import { Platform } from 'react-native';
import * as Picker from 'expo-image-picker';
import { ImageManipulator, SaveFormat } from 'expo-image-manipulator';

export async function choosePhoto(source: 'camera' | 'gallery') {
  if (source === 'camera' && Platform.OS !== 'web') {
    const permission = await Picker.requestCameraPermissionsAsync();
    if (!permission.granted)
      throw new Error(
        'Kamera izni verilmedi. Cihaz ayarlarından izin verebilir veya galeriden seçebilirsin.',
      );
  }
  const options: Picker.ImagePickerOptions = {
    mediaTypes: ['images'],
    allowsEditing: true,
    aspect: [1, 1],
    quality: 1,
    exif: false,
  };
  const result =
    source === 'camera'
      ? await Picker.launchCameraAsync(options)
      : await Picker.launchImageLibraryAsync(options);
  if (result.canceled) return null;
  return optimizePhoto(result.assets[0]);
}

export async function optimizePhoto(asset: { uri: string; width: number; height: number }) {
  const context = ImageManipulator.manipulate(asset.uri);
  // Görsel büyütülmez; uzun kenar en fazla 1000 px olacak şekilde oran korunur.
  if (Math.max(asset.width, asset.height) > 1000) {
    context.resize(asset.width >= asset.height ? { width: 1000 } : { height: 1000 });
  }
  const rendered = await context.renderAsync();
  const image = await rendered.saveAsync({
    format: SaveFormat.JPEG,
    compress: 0.75,
    base64: Platform.OS === 'web',
  });
  return Platform.OS === 'web' ? `data:image/jpeg;base64,${image.base64}` : image.uri;
}
