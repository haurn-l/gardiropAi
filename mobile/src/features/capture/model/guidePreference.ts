import AsyncStorage from '@react-native-async-storage/async-storage';

// Bu tercih yalnızca cihazın kamera rehberini etkiler.
const key = 'gardiropai:skip-photo-guide';
export async function skipsPhotoGuide() {
  return (await AsyncStorage.getItem(key)) === 'yes';
}
export function rememberPhotoGuide(skip: boolean) {
  return AsyncStorage.setItem(key, skip ? 'yes' : 'no');
}
