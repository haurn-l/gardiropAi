import { goBack } from '../../../shared/navigation/goBack';
import { useState } from 'react';
import { View, useWindowDimensions } from 'react-native';
import { router, useLocalSearchParams } from 'expo-router';
import { useStore } from '../../../shared/state/store';
import { useServerAction } from '../../../shared/state/useServerAction';
import {
  removeClothing,
  setClothingStatus,
  rateClothing,
  setFavorite,
  wearClothing,
} from '../../../shared/state/actions';
import { Page } from '../../../shared/ui/Page';
import { Header } from '../../../shared/ui/Header';
import { Text } from '../../../shared/ui/Text';
import { Button } from '../../../shared/ui/Button';
import { Feedback } from '../../../shared/ui/Feedback';
import { Chips } from '../../../shared/ui/Chips';
import { Rating } from '../../../shared/ui/Rating';
import { ConfirmDialog } from '../../../shared/ui/ConfirmDialog';
import { GarmentImage } from '../components/GarmentImage';
import { ClothingFacts } from '../components/ClothingFacts';
import { ClothingStatusControl } from '../components/ClothingStatusControl';
import { categories } from '../model/types';

export function ClothingDetailScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const item = useStore('clothes').find((item) => item.id === id);
  const [photo, setPhoto] = useState<'front' | 'back'>('front');
  const [deleting, setDeleting] = useState(false);
  const { run, busy } = useServerAction();
  const wide = useWindowDimensions().width > 760;
  if (!item)
    return (
      <Feedback
        title="Bu parça bulunamadı"
        action={{ label: 'Gardırobuma dön', onPress: () => router.replace('/') }}
      />
    );
  return (
    <Page>
      <Header
        title="Parça detayları"
        onBack={goBack}
        action={{
          icon: 'heart',
          label: item.favorite ? 'Favorilerden çıkar' : 'Favorilere ekle',
          onPress: () => void run(() => setFavorite(item)),
        }}
      />
      <View style={{ flexDirection: wide ? 'row' : 'column', gap: 32 }}>
        <View style={{ flex: wide ? 1 : undefined, gap: 12 }}>
          <GarmentImage
            image={photo === 'back' && item.backImage ? item.backImage : item.image}
            label={item.name}
            style={{ height: wide ? 500 : 340, borderRadius: 24 }}
          />
          {item.backImage && (
            <Chips value={photo} onChange={setPhoto} options={[
              { value: 'front', label: 'Ön fotoğraf' },
              { value: 'back', label: 'Arka fotoğraf' },
            ]} />
          )}
        </View>
        <View style={{ flex: 1, gap: 22 }}>
          <Text variant="label" muted>
            {categories[item.category].toLocaleUpperCase('tr-TR')}
          </Text>
          <Text variant="title">{item.name}</Text>
          <ClothingFacts item={item} />
          <Text variant="strong">Kullanım durumu</Text>
          <ClothingStatusControl
            value={item.status}
            disabled={busy}
            onChange={(status) => void run(() => setClothingStatus(item.id, status))}
          />
          <Button
            label="Giydim"
            icon="check"
            disabled={busy || item.status !== 'TEMIZ'}
            onPress={() => void run(() => wearClothing(item.id))}
          />
          <Text variant="strong">Bu parçayı ne kadar seviyorsun?</Text>
          <Rating
            value={item.rating}
            disabled={busy}
            onChange={(rating) => void run(() => rateClothing(item.id, rating))}
          />
          <Button
            label="Bilgileri düzenle"
            icon="settings"
            onPress={() => router.push(`/edit/${item.id}`)}
          />
          <Button
            label="Gardıroptan kaldır"
            icon="trash"
            variant="ghost"
            onPress={() => setDeleting(true)}
          />
        </View>
      </View>
      <ConfirmDialog
        visible={deleting}
        busy={busy}
        title="Bu parça kaldırılsın mı?"
        description="Kıyafet sunucudaki gardırobundan kaldırılır."
        onCancel={() => setDeleting(false)}
        onConfirm={() => {
          void run(() => removeClothing(item.id), () => {
            setDeleting(false);
            router.replace('/');
          });
        }}
      />
    </Page>
  );
}
