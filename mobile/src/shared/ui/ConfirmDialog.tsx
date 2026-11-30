import { Modal, Pressable, ScrollView, StyleSheet, View } from 'react-native';
import { colors, radius, space } from '../theme/tokens';
import { Button } from './Button';
import { Text } from './Text';

export type ConfirmDialogProps = {
  visible: boolean;
  title: string;
  description: string;
  confirmLabel?: string;
  cancelLabel?: string;
  busy?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
};

/**
 * Silme veya kaydedilmemiş değişiklikten çıkış gibi kritik kararlar için
 *  erişilebilir onay penceresidir. Meşgulken kapanmayı ve çift onayı engeller.
 */
export function ConfirmDialog({
  visible,
  title,
  description,
  confirmLabel = 'Sil',
  cancelLabel = 'Vazgeç',
  busy = false,
  onConfirm,
  onCancel,
}: ConfirmDialogProps) {
  function handleDismiss() {
    if (!busy) {
      onCancel();
    }
  }

  return (
    <Modal
      visible={visible}
      transparent
      animationType="fade"
      statusBarTranslucent
      onRequestClose={handleDismiss}
    >
      <View style={styles.overlay}>
        <Pressable
          accessible={false}
          disabled={busy}
          onPress={handleDismiss}
          style={[StyleSheet.absoluteFill, styles.backdrop]}
        />
        <View style={styles.card} accessibilityViewIsModal>
          <ScrollView bounces={false} contentContainerStyle={styles.body}>
            <Text variant="heading">{title}</Text>
            <Text muted>{description}</Text>

            <View style={styles.actions}>
              <Button
                label={cancelLabel}
                variant="secondary"
                disabled={busy}
                onPress={handleDismiss}
                style={styles.actionButton}
              />
              <Button
                label={confirmLabel}
                variant="danger"
                busy={busy}
                disabled={busy}
                onPress={onConfirm}
                style={styles.actionButton}
              />
            </View>
          </ScrollView>
        </View>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  overlay: {
    flex: 1,
    justifyContent: 'center',
    padding: space.lg,
    alignItems: 'center',
  },
  backdrop: {
    backgroundColor: colors.ink,
    opacity: 0.45,
  },
  card: {
    width: '100%',
    maxWidth: 420,
    maxHeight: '85%',
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.line,
    backgroundColor: colors.surface,
    overflow: 'hidden',
  },
  body: {
    padding: space.lg,
    gap: space.md,
  },
  actions: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    justifyContent: 'flex-end',
    gap: space.sm,
    paddingTop: space.xs,
  },
  actionButton: {
    flexGrow: 1,
  },
});
