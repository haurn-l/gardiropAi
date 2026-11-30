import { goBack } from '../../../shared/navigation/goBack';
import { useState } from 'react';
import { router, useLocalSearchParams, usePreventRemove } from 'expo-router';
import { useStore } from '../../../shared/state/store';
import { useServerAction } from '../../../shared/state/useServerAction';
import { wearOutfit } from '../services/wearOutfit';
import { changeOutfit, deleteOutfit } from '../services/outfitActions';
import { Page } from '../../../shared/ui/Page';
import { Header } from '../../../shared/ui/Header';
import { Text } from '../../../shared/ui/Text';
import { Button } from '../../../shared/ui/Button';
import { Rating } from '../../../shared/ui/Rating';
import { Feedback } from '../../../shared/ui/Feedback';
import { ConfirmDialog } from '../../../shared/ui/ConfirmDialog';
import { OutfitItemList } from '../components/OutfitItemList';
import { formatOutfitDate } from '../model/outfitDate';

export function OutfitDetailScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const outfit = useStore('outfits').find((o) => o.id === id);
  const [deleting, setDeleting] = useState(false);
  const { run, busy } = useServerAction();
  const allowNavigation = usePreventRemove(busy);
  if (!outfit)
    return (
      <Feedback
        title="Kombin bulunamadı"
        action={{ label: 'Kombinlerime dön', onPress: () => router.replace('/outfits') }}
      />
    );
  return (
    <Page style={{ maxWidth: 850 }}>
      <Header
        title="Kombin detayları"
        onBack={() => { if (!busy) goBack(); }}
        action={{
          icon: 'heart',
          label: outfit.favorite ? 'Favorilerden çıkar' : 'Favorilere ekle',
          onPress: () => void run(() => changeOutfit(id, { favorite: !outfit.favorite })),
        }}
      />
      <Text variant="title">{outfit.name}</Text>
      <Text muted>
        {formatOutfitDate(outfit.createdAt)} · {outfit.items.length} parça ·{' '}
        {outfit.favorite ? 'Favorilerinde' : 'Stil günlüğünde'}
      </Text>
      <Text variant="strong">Bu kombin sana ne kadar uydu?</Text>
      <Rating
        value={outfit.rating}
        allowClear={false}
        disabled={busy}
        onChange={(rating) => void run(() => changeOutfit(id, { rating }))}
      />
      <OutfitItemList items={outfit.items} />
      <Button
        label="Bu kombini giydim"
        icon="check"
        disabled={busy || !outfit.items.some((item) => !item.deleted)}
        onPress={() => void run(() => wearOutfit(id))}
      />
      <Text muted variant="caption">
        Kombindeki temiz parçalar kirli olarak işaretlenir.
      </Text>
      <Button label="Kombini sil" icon="trash" variant="ghost" disabled={busy} onPress={() => setDeleting(true)} />
      <ConfirmDialog
        visible={deleting}
        busy={busy}
        title="Kombin silinsin mi?"
        description="Sunucudaki kombin kaydı kaldırılır."
        onCancel={() => setDeleting(false)}
        onConfirm={() => {
          void run(() => deleteOutfit(id), () => {
            setDeleting(false);
            // Başarılı silme sonunda listeye geçmeden önce geri dönüş kilidini kaldır.
            allowNavigation();
            router.replace('/outfits');
          });
        }}
      />
    </Page>
  );
}
