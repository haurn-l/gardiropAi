import { useCallback, useRef, useState } from 'react';
import { View, StyleSheet, Linking } from 'react-native';
import { CameraView, useCameraPermissions } from 'expo-camera';
import { Redirect, router, useFocusEffect } from 'expo-router';
import { Page } from '../../../shared/ui/Page';
import { Header } from '../../../shared/ui/Header';
import { Button } from '../../../shared/ui/Button';
import { Text } from '../../../shared/ui/Text';
import { colors } from '../../../shared/theme/tokens';
import { discardCapture } from '../services/upload';
import { choosePhoto, optimizePhoto } from '../services/photos';
import { getCapture, takePhoto } from '../model/captureDraft';
import { goBack } from '../../../shared/navigation/goBack';

export function CaptureScreen() {
  const camera = useRef<CameraView>(null);
  const [permission, requestPermission] = useCameraPermissions();
  const [focused, setFocused] = useState(false);
  const [ready, setReady] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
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
  if (!getCapture()) return <Redirect href="/add" />;
  async function capture(source: 'camera' | 'gallery') {
    if (busy) return;
    setBusy(true);
    setError('');
    try {
      let image: string | null = null;
      if (source === 'gallery') image = await choosePhoto('gallery');
      else {
        const photo = await camera.current?.takePictureAsync({ quality: 1, exif: false });
        if (photo) image = await optimizePhoto(photo);
      }
      if (image) {
        await discardCapture();
        takePhoto(image);
        router.push('/review');
      }
    } catch {
      setError('Fotoğraf alınamadı. Tekrar deneyebilir veya galeriden seçebilirsin.');
    } finally {
      setBusy(false);
    }
  }
  return (
    <Page style={{ maxWidth: 700 }}>
      <Header title="Kıyafetini kadraja al" onBack={goBack} />
      <View style={styles.preview}>
        {permission?.granted && focused ? (
          <CameraView
            ref={camera}
            style={StyleSheet.absoluteFill}
            facing="back"
            onCameraReady={() => setReady(true)}
            onMountError={() =>
              setError('Bu cihazda kamera kullanılamıyor. Galeriden bir fotoğraf seçebilirsin.')
            }
          />
        ) : (
          <View style={styles.permission}>
            <Text style={{ color: colors.white, textAlign: 'center' }}>
              Kıyafetini çekmek için kameraya erişim gerekiyor.
            </Text>
            <Button
              label={permission?.canAskAgain === false ? 'Cihaz ayarlarını aç' : 'Kamera izni ver'}
              onPress={() => {
                if (permission?.canAskAgain === false) void Linking.openSettings();
                else void requestPermission();
              }}
            />
          </View>
        )}
        {permission?.granted && <View pointerEvents="none" style={styles.frame} />}
      </View>
      <Text variant="caption" muted>
        Tek bir parçayı, düz zeminde ve iyi ışıkta çek.
      </Text>
      <Button
        label="Fotoğrafı çek"
        icon="camera"
        disabled={!ready || busy}
        busy={busy}
        onPress={() => void capture('camera')}
      />
      <Button
        label="Galeriden seç"
        icon="image"
        variant="secondary"
        disabled={busy}
        onPress={() => void capture('gallery')}
      />
      {!!error && (
        <Text accessibilityRole="alert" style={{ color: colors.danger }}>
          {error}
        </Text>
      )}
    </Page>
  );
}
const styles = StyleSheet.create({
  preview: {
    height: 360,
    backgroundColor: colors.ink,
    borderRadius: 24,
    overflow: 'hidden',
    justifyContent: 'center',
  },
  permission: { padding: 28, gap: 20, alignItems: 'center' },
  frame: {
    position: 'absolute',
    top: '10%',
    left: '12%',
    width: '76%',
    height: '80%',
    borderWidth: 1,
    borderColor: '#FFFFFFAA',
    borderRadius: 20,
    borderStyle: 'dashed',
  },
});
