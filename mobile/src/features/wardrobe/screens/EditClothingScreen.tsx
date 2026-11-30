import { goBack } from '../../../shared/navigation/goBack';
import { router, useLocalSearchParams } from 'expo-router';
import { useStore } from '../../../shared/state/store';
import { useServerAction } from '../../../shared/state/useServerAction';
import { editClothing } from '../../../shared/state/actions';
import { Page } from '../../../shared/ui/Page';
import { Header } from '../../../shared/ui/Header';
import { Feedback } from '../../../shared/ui/Feedback';
import { ClothingForm } from '../components/ClothingForm';

export function EditClothingScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const item = useStore('clothes').find((item) => item.id === id);
  const { run, busy } = useServerAction();
  if (!item)
    return (
      <Feedback
        title="Parça bulunamadı"
        action={{ label: 'Gardırobuma dön', onPress: () => router.replace('/') }}
      />
    );
  return (
    <Page style={{ maxWidth: 700 }}>
      <Header title="Parçanı düzenle" onBack={goBack} />
      <ClothingForm
        initial={item}
        busy={busy}
        onSave={(draft) => void run(() => editClothing(item, draft), goBack)}
      />
    </Page>
  );
}
