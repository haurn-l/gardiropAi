import { useCallback, useRef, useState } from 'react';
import { type CameraView, useCameraPermissions } from 'expo-camera';
import { Redirect, router, useFocusEffect, usePreventRemove } from 'expo-router';
import { Page } from '../../../shared/ui/Page';
import { Header } from '../../../shared/ui/Header';
import { Button } from '../../../shared/ui/Button';
import { Text } from '../../../shared/ui/Text';
import { colors } from '../../../shared/theme/tokens';
import { CameraPreview } from '../components/CameraPreview';
import { sendVisionPhoto, discardVisionCapture } from '../services/visionCapture';
import { discardCapture } from '../services/upload';
import { choosePhoto, optimizePhoto } from '../services/photos';
import { getCapture, startCapture, takePhoto } from '../model/captureDraft';
import { goBack } from '../../../shared/navigation/goBack';

export function CaptureScreen() {
  const camera = useRef<CameraView>(null);
  const taking = useRef(false);
  const [permission, requestPermission] = useCameraPermissions();
  const [focused, setFocused] = useState(false);
  const [ready, setReady] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [cameraVersion, redraw] = useState(0);
  // İnceleme ekranına geçince kamerayı sök; arka planda donanımı açık tutma.
  useFocusEffect(
    useCallback(() => {
      setFocused(true);
      return () => {
        setFocused(false);
        setReady(false);
      };
    }, []),
  );
  usePreventRemove(busy);
  const session = getCapture();
  const vision = session?.vision;
  if (!session) return <Redirect href="/add" />;
  const back = !!vision?.latest;
  const retrying = !!vision?.upload;
  const finished = !!vision?.backSubmitted;

  async function capture(source: 'camera' | 'gallery' | 'retry') {
    if (!session || taking.current || vision?.backSubmitted) return;
    taking.current = true;
    setBusy(true);
    setError('');
    try {
      let image: string | null = null;
      if (source === 'gallery') image = await choosePhoto('gallery');
      else if (source === 'camera') {
        const photo = await camera.current?.takePictureAsync({ quality: 1, exif: false });
        if (photo) image = await optimizePhoto(photo);
      }
      if (!image && source !== 'retry') return;
      if (session !== getCapture()) return;
      if (vision) {
        await sendVisionPhoto(session, image ?? undefined);
        if (vision.backSubmitted) router.push('/review');
      } else if (image) {
        await discardCapture();
        takePhoto(image);
        router.push('/review');
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Fotoğraf alınamadı. Tekrar dene.');
    } finally {
      taking.current = false;
      setBusy(false);
    }
  }
  return (
    <Page style={{ maxWidth: 700 }}>
      <Header title={vision ? (back ? '2 / 2 · Arka fotoğraf' : '1 / 2 · Ön fotoğraf') : 'Kıyafetini kadraja al'}
        onBack={() => { if (!taking.current) goBack(); }} />
      {finished ? (
        <>
          <Button label="Analize dön" onPress={() => router.push('/review')} />
          <Button label="Fotoğrafları yeniden çek" variant="secondary" onPress={() => {
            if (!vision) return;
            void discardVisionCapture(vision).catch(() => undefined);
            startCapture(session.details, 'vision');
            setError('');
            setReady(false);
            redraw((value) => value + 1);
          }} />
        </>
      ) : (
        <>
          <CameraPreview
            key={cameraVersion}
            camera={camera}
            focused={focused}
            permission={permission}
            onPermission={() => void requestPermission()}
            onReady={() => setReady(true)}
            onFailed={() => setError('Bu cihazda kamera kullanılamıyor. Galeriden bir fotoğraf seçebilirsin.')}
          />
          <Text variant="caption" muted>
            {back ? 'Aynı parçayı çevirip arka yüzünü çek.' : 'Tek bir parçayı, düz zeminde ve iyi ışıkta çek.'}
          </Text>
          <Button label="Fotoğrafı çek" icon="camera" disabled={!ready || busy || retrying}
            busy={busy} onPress={() => void capture('camera')} />
          <Button label="Galeriden seç" icon="image" variant="secondary" disabled={busy || retrying}
            onPress={() => void capture('gallery')} />
          {retrying && (
            <Button label="Aynı fotoğrafı tekrar gönder" busy={busy} onPress={() => void capture('retry')} />
          )}
          {!!error && <Text accessibilityRole="alert" style={{ color: colors.danger }}>{error}</Text>}
        </>
      )}
    </Page>
  );
}
