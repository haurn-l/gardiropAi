import { router, usePreventRemove } from 'expo-router';
import { View } from 'react-native';
import { ApiError } from '../../../shared/api/client';
import { apiUrl } from '../../../shared/api/server';
import { receivedClothing } from '../../../shared/state/collection';
import { useServerAction } from '../../../shared/state/useServerAction';
import { Button } from '../../../shared/ui/Button';
import { Feedback } from '../../../shared/ui/Feedback';
import { Header } from '../../../shared/ui/Header';
import { Page } from '../../../shared/ui/Page';
import { Text } from '../../../shared/ui/Text';
import { ClothingForm } from '../../wardrobe/components/ClothingForm';
import { GarmentImage } from '../../wardrobe/components/GarmentImage';
import type { ClothingDraft } from '../../wardrobe/model/clothingDraft';
import { toClothing } from '../../wardrobe/services/clothingApi';
import { clearCapture, startCapture } from '../model/captureDraft';
import { useVisionProgress } from '../model/useVisionProgress';
import { applyVisionSuggestions, type VisionCapture } from '../model/visionDraft';
import { fetchVisionDraft } from '../services/visionApi';
import { discardVisionCapture, saveVisionCapture } from '../services/visionCapture';

export function VisionReview({ vision, details }: { vision: VisionCapture; details: ClothingDraft }) {
  const { draft, error, retry } = useVisionProgress(vision);
  const { busy, run } = useServerAction();
  const allowNavigation = usePreventRemove(busy);
  function retake() {
    if (busy) return;
    void discardVisionCapture(vision).catch(() => undefined);
    startCapture(details, 'vision');
    router.back();
  }
  function finish() {
    clearCapture();
    allowNavigation();
    router.dismissTo('/');
  }

  const photos = draft?.status === 'READY' && draft.frontImageUrl && draft.backImageUrl
    ? [
      { label: 'Ön fotoğraf', url: draft.frontImageUrl },
      { label: 'Arka fotoğraf', url: draft.backImageUrl },
    ] : null;
  const ready = !!photos;
  const failed = draft?.status === 'FAILED' || draft?.status === 'CANCELLED' || (draft?.status === 'READY' && !ready);

  function save(edited: ClothingDraft) {
    void run(async () => {
      try {
        return receivedClothing(toClothing(await saveVisionCapture(vision, edited)));
      } catch (cause) {
        if (cause instanceof ApiError && cause.status === 409 && draft) {
          const updated = await fetchVisionDraft(draft.draftId).catch(() => null);
          if (updated && updated.revision !== draft.revision) {
            throw new Error('Fotoğraf taslağının sürümü değişti. Fotoğrafları yeniden çek.');
          }
        }
        throw cause;
      }
    }, finish);
  }

  return (
    <Page style={{ maxWidth: 700 }}>
      <Header title={ready ? 'Fotoğrafları onayla' : 'Fotoğraf analizi'}
        onBack={() => { if (!busy) router.back(); }} />
      {photos && draft ? (
        <>
          <View style={{ flexDirection: 'row', gap: 12 }}>
            {photos.map(({ label, url }) => (
              <View key={label} style={{ flex: 1, gap: 8 }}>
                <Text variant="label">{label}</Text>
                <GarmentImage
                  image={new URL(url, apiUrl).href}
                  label={label}
                  style={{ aspectRatio: 1, borderRadius: 16 }}
                />
              </View>
            ))}
          </View>
          <ClothingForm initial={applyVisionSuggestions(details, draft)}
            lockCategory busy={busy} onSave={save} />
        </>
      ) : draft?.status === 'SAVED' ? (
        <Feedback title="Kıyafet kaydedildi" action={{ label: 'Gardırobuma dön', onPress: finish }} />
      ) : error || failed ? (
        <Feedback title="Analiz sonucu alınamadı"
          description={error || draft?.error?.message || 'Ön ve arka görselleri yeniden çek.'}
          action={error ? { label: 'Sonucu tekrar kontrol et', onPress: retry } : undefined} />
      ) : (
        <Feedback loading title="Ön ve arka fotoğraf işleniyor" />
      )}
      {draft?.status !== 'SAVED' && (
        <Button label="Fotoğrafları yeniden çek" icon="camera" variant="secondary" disabled={busy} onPress={retake} />
      )}
    </Page>
  );
}
