import { useState } from 'react';
import { router } from 'expo-router';
import { Page } from '../../../shared/ui/Page';
import { Header } from '../../../shared/ui/Header';
import { Button } from '../../../shared/ui/Button';
import { applyChange, useStore } from '../../../shared/state/store';
import { useServerAction } from '../../../shared/state/useServerAction';
import { goBack } from '../../../shared/navigation/goBack';
import { saveStyles } from '../services/profileApi';

const options = ['Zamansız', 'Rahat', 'Şehirli', 'Klasik'];
export function OnboardingScreen() {
  const preferences = useStore('preferences');
  const [draft, setDraft] = useState<string[] | null>(null);
  const selected = draft ?? preferences.styles;
  const { busy, run } = useServerAction();
  return (
    <Page>
      <Header title="Stil tercihlerin" subtitle="Sana uyan stilleri seç." onBack={goBack} />
      {[...new Set([...options, ...preferences.styles])].map((style) => (
        <Button
          key={style}
          label={style}
          variant={selected.includes(style) ? 'primary' : 'secondary'}
          icon={selected.includes(style) ? 'check' : 'plus'}
          disabled={busy}
          onPress={() =>
            setDraft(selected.includes(style) ? selected.filter((v) => v !== style) : [...selected, style])
          }
        />
      ))}
      <Button
        label="Tercihlerimi kaydet"
        busy={busy}
        onPress={() =>
          void run(
            () => saveStyles(selected).then((profile) => applyChange('preferences', () => profile)),
            () => router.replace('/profile'),
          )
        }
      />
    </Page>
  );
}
