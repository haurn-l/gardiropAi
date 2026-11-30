import { router } from 'expo-router';
import { Feedback } from '../shared/ui/Feedback';

export default function NotFound() {
  return (
    <Feedback
      title="Sayfa bulunamadı"
      action={{ label: 'Gardırobuma dön', onPress: () => router.replace('/') }}
    />
  );
}
