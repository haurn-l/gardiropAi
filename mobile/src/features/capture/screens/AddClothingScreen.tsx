import { useEffect, useState } from 'react';
import { Alert } from 'react-native';
import { router } from 'expo-router';
import { goBack } from '../../../shared/navigation/goBack';
import { Page } from '../../../shared/ui/Page';
import { Header } from '../../../shared/ui/Header';
import { Chips } from '../../../shared/ui/Chips';
import { Text } from '../../../shared/ui/Text';
import { ClothingForm } from '../../wardrobe/components/ClothingForm';
import { discardActiveCapture } from '../services/captureCleanup';
import { rememberPhotoGuide, skipsPhotoGuide } from '../model/guidePreference';
import { clearCapture, startCapture, type CaptureMode } from '../model/captureDraft';
import { PhotoGuide } from '../components/PhotoGuide';

export function AddClothingScreen() {
  const [mode, setMode] = useState<CaptureMode>('vision');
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
      void discardActiveCapture().catch(() => undefined);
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
      {!guide && (
        <Chips<CaptureMode>
          value={mode}
          onChange={setMode}
          options={[
            { value: 'vision', label: 'Ön ve arka · AI analizi' },
            { value: 'single', label: 'Tek fotoğraf' },
          ]}
        />
      )}
      <ClothingForm
        hidden={guide}
        submitLabel="Fotoğrafa geç"
        onSave={(details) => {
          if (mode === 'vision' && details.category === 'EKIPMAN') {
            Alert.alert('Ekipman ekle', 'Ekipman için Tek fotoğraf seçeneğini kullan.');
            return;
          }
          void discardActiveCapture().catch(() => undefined);
          startCapture(details, mode);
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
