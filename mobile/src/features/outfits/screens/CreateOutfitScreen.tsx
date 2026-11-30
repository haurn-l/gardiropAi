import { useState } from 'react';
import { router } from 'expo-router';
import { Page } from '../../../shared/ui/Page';
import { Header } from '../../../shared/ui/Header';
import { Button } from '../../../shared/ui/Button';
import { Feedback } from '../../../shared/ui/Feedback';
import { useServerAction } from '../../../shared/state/useServerAction';
import { useStore } from '../../../shared/state/store';
import { goBack } from '../../../shared/navigation/goBack';
import { createOutfit } from '../services/outfitActions';

export function CreateOutfitScreen() {
  const clothes = useStore('clothes');
  const [selected, setSelected] = useState<string[]>([]);
  const { run, busy } = useServerAction();
  const ids = selected.filter((id) => clothes.some((item) => item.id === id));
  return (
    <Page>
      <Header title="Kombin oluştur" onBack={goBack} subtitle="Birlikte giyeceğin parçaları seç." />
      {!clothes.length && (
        <Feedback
          title="Henüz kıyafet yok"
          action={{ label: 'Kıyafet ekle', onPress: () => router.push('/add') }}
        />
      )}
      {clothes.map((item) => (
        <Button
          key={item.id}
          label={item.name}
          icon={ids.includes(item.id) ? 'check' : 'plus'}
          variant={ids.includes(item.id) ? 'primary' : 'secondary'}
          disabled={busy}
          onPress={() =>
            setSelected((previous) =>
              previous.includes(item.id)
                ? previous.filter((id) => id !== item.id)
                : [...previous, item.id],
            )
          }
        />
      ))}
      <Button
        label="Kombini kaydet"
        disabled={!ids.length}
        busy={busy}
        onPress={() =>
          void run(
            () => createOutfit(ids),
            (outfit) => router.replace(`/outfit/${outfit.id}`),
          )
        }
      />
    </Page>
  );
}
