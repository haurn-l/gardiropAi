import { useFonts } from 'expo-font';
import type { TextStyle } from 'react-native';

export const studioCover: number = require('../../../../assets/chat/editorial-wardrobe.jpg');
export const sampleLook: number = require('../../../../assets/chat/sample-outfit.jpg');

const family = 'DMSansSemibold';
const fonts = { [family]: require('../../../../assets/chat/DMSans-SemiBold.ttf') };
const heading: TextStyle = { fontFamily: family };
const systemHeading: TextStyle = { fontWeight: '600' };

export function useChatHeading() {
  const [loaded] = useFonts(fonts);
  return loaded ? heading : systemHeading;
}
