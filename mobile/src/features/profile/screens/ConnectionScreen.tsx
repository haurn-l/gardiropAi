import { useStore, refresh } from '../../../shared/state/store';
import { apiUrl } from '../../../shared/api/server';
import { goBack } from '../../../shared/navigation/goBack';
import { Page } from '../../../shared/ui/Page';
import { Header } from '../../../shared/ui/Header';
import { Text } from '../../../shared/ui/Text';
import { Button } from '../../../shared/ui/Button';

export function ConnectionScreen() {
  const clothes = useStore('clothes');
  const error = useStore('errors').clothes;
  return (
    <Page>
      <Header title="Sunucu bağlantısı" onBack={goBack} />
      <Text>{apiUrl}</Text>
      <Text>{error || `Gardıropta ${clothes.length} parça var.`}</Text>
      <Button label="Yenile" onPress={() => void refresh('clothes', true)} />
    </Page>
  );
}
