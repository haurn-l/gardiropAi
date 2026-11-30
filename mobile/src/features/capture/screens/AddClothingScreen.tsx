import { useEffect, useState } from 'react';
import { router } from 'expo-router';
import { goBack } from '../../../shared/navigation/goBack';
import { Page } from '../../../shared/ui/Page';
import { Header } from '../../../shared/ui/Header';
import { Text } from '../../../shared/ui/Text';
import { ClothingForm } from '../../wardrobe/components/ClothingForm';
import { discardCapture } from '../services/upload';
import { rememberPhotoGuide, skipsPhotoGuide } from '../model/guidePreference';
import { clearCapture, startCapture } from '../model/captureDraft';
import { PhotoGuide } from '../components/PhotoGuide';

export function AddClothingScreen() {
  const [skipGuide, setSkipGuide] = useState(false);
  useEffect(() => {
    void skipsPhotoGuide()
      .then(setSkipGuide)
      .catch(() => undefined);
  }, []);
  const [guide, setGuide] = useState(false);
  const [skipNextTime, setSkipNextTime] = useState(false);
  useEffect(
    () => () => {
      void discardCapture().catch(() => undefined);
      clearCapture();
    },
    [],
  );
  return (
    <Page style={{ maxWidth: 720 }}>
      <Header
        title={guide ? 'Fotoğraf için hazırlan' : 'Yeni kıyafet'}
        onBack={guide ? () => setGuide(false) : goBack}
      />
      {guide && (
        <PhotoGuide
          skipNextTime={skipNextTime}
          onSkipChange={setSkipNextTime}
          onCancel={() => setGuide(false)}
          onContinue={() => {
            void rememberPhotoGuide(skipNextTime).catch(() => undefined);
            setSkipGuide(skipNextTime);
            setGuide(false);
            router.push('/capture');
          }}
        />
      )}
      <ClothingForm
        hidden={guide}
        submitLabel="Fotoğrafa geç"
        onSave={(details) => {
          void discardCapture().catch(() => undefined);
          startCapture(details);
          if (skipGuide) router.push('/capture');
          else {
            setSkipNextTime(false);
            setGuide(true);
          }
        }}
      />
      {!guide && (
        <Text muted variant="caption">
          Sonraki adımda fotoğraf çekebilir veya galeriden seçebilirsin.
        </Text>
      )}
    </Page>
  );
}
