import type { RefObject } from 'react';
import { Linking, StyleSheet, View } from 'react-native';
import { CameraView, type PermissionResponse } from 'expo-camera';
import { colors } from '../../../shared/theme/tokens';
import { Button } from '../../../shared/ui/Button';
import { Text } from '../../../shared/ui/Text';

type Props = {
  camera: RefObject<CameraView | null>;
  focused: boolean;
  permission: PermissionResponse | null;
  onPermission: () => void;
  onReady: () => void;
  onFailed: () => void;
};

export function CameraPreview({ camera, focused, permission, onPermission, onReady, onFailed }: Props) {
  return (
    <View style={styles.preview}>
      {permission?.granted && focused ? (
        <CameraView
          ref={camera}
          style={StyleSheet.absoluteFill}
          facing="back"
          onCameraReady={onReady}
          onMountError={onFailed}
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
              else onPermission();
            }}
          />
        </View>
      )}
      {permission?.granted && <View pointerEvents="none" style={styles.frame} />}
    </View>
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
