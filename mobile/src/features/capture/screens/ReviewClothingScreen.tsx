import { Redirect, router } from 'expo-router';
import { Page } from '../../../shared/ui/Page';
import { Header } from '../../../shared/ui/Header';
import { Text } from '../../../shared/ui/Text';
import { Button } from '../../../shared/ui/Button';
import { useServerAction } from '../../../shared/state/useServerAction';
import { GarmentImage } from '../../wardrobe/components/GarmentImage';
import { ClothingFacts } from '../../wardrobe/components/ClothingFacts';
import { receivedClothing } from '../../../shared/state/collection';
import { toClothing } from '../../wardrobe/services/clothingApi';
import { clearCapture, getCapture } from '../model/captureDraft';
import { VisionReview } from '../components/VisionReview';
import { discardCapture, uploadCapture } from '../services/upload';

export function ReviewClothingScreen() {
  const capture = getCapture();
  if (!capture) return <Redirect href="/add" />;
  if (capture.vision) {
    return capture.vision.backSubmitted
      ? <VisionReview vision={capture.vision} details={capture.details} />
      : <Redirect href="/capture" />;
  }
  return <SinglePhotoReview />;
}

function SinglePhotoReview() {
  const capture = getCapture();
  const { busy, run } = useServerAction();
  if (!capture?.image) return <Redirect href="/capture" />;
  const { details, image } = capture;
  const retake = () => {
    if (!busy) void run(discardCapture, () => router.back());
  };
  return (
    <Page style={{ maxWidth: 700 }}>
      <Header title="Fotoğrafı onayla" onBack={retake} />
      <GarmentImage image={image} label={details.name} style={{ height: 300, borderRadius: 20 }} />
      <Text variant="heading">{details.name}</Text>
      <ClothingFacts item={details} />
      <Button
        label="Gardırobuma kaydet"
        icon="check"
        busy={busy}
        onPress={() =>
          void run(
            () => uploadCapture().then((row) => receivedClothing(toClothing(row))),
            () => {
              clearCapture();
              router.dismissTo('/');
            },
          )
        }
      />
      <Button label="Tekrar çek" icon="camera" variant="secondary" disabled={busy} onPress={retake} />
    </Page>
  );
}
