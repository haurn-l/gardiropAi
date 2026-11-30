import { useState } from 'react';
import { View } from 'react-native';
import { Button } from '../../../shared/ui/Button';
import { categories, seasons, type Category, type Season } from '../model/types';
import { blankDraft, type ClothingDraft } from '../model/clothingDraft';
import { validateClothingDraft } from '../model/validateClothingDraft';
import { FormChoiceGroup, FormTextField } from './ClothingFormInputs';

const categoryOptions = (Object.entries(categories) as [Category, string][])
  .map(([value, label]) => ({ value, label }));
const seasonOptions = (Object.entries(seasons) as [Season, string][])
  .map(([value, label]) => ({ value, label }));
const printOptions = [
  { value: false, label: 'Düz' },
  { value: true, label: 'Desenli' },
];

export function ClothingForm({
  initial = blankDraft,
  onSave,
  busy,
  hidden,
  lockCategory,
  submitLabel = 'Gardırobuma kaydet',
}: {
  initial?: ClothingDraft;
  onSave: (draft: ClothingDraft) => void;
  busy?: boolean;
  hidden?: boolean;
  lockCategory?: boolean;
  submitLabel?: string;
}) {
  const [draft, setDraft] = useState(initial);
  const [submitted, setSubmitted] = useState(false);
  const validation = validateClothingDraft(draft);
  const errors = !submitted || validation.valid ? {} : validation.errors;

  function update(patch: Partial<ClothingDraft>) {
    setDraft((current) => ({ ...current, ...patch }));
  }

  function save() {
    setSubmitted(true);
    if (validation.valid && !busy) onSave(validation.value);
  }

  if (hidden) return null;
  return (
    <View style={{ gap: 22 }}>
      <FormTextField
        label="Parçanın adı"
        placeholder="Örn. Krem keten gömlek"
        value={draft.name}
        maxLength={60}
        onChangeText={(name) => update({ name })}
        error={errors.name}
        disabled={busy}
      />
      <FormChoiceGroup
        label="Kategori" options={categoryOptions} value={draft.category}
        onSelect={(category) => update({ category })} error={errors.category} disabled={busy || lockCategory}
      />
      <FormTextField
        label="Renk"
        placeholder="Örn. Krem"
        value={draft.color}
        maxLength={30}
        onChangeText={(color) => update({ color })}
        error={errors.color}
        disabled={busy}
      />
      <FormTextField
        label="Alt tür (isteğe bağlı)"
        placeholder="Örn. Gömlek, tişört, pantolon"
        value={draft.subCategory ?? ''}
        maxLength={40}
        onChangeText={(subCategory) => update({ subCategory })}
        error={errors.subCategory}
        disabled={busy}
      />
      <FormChoiceGroup
        label="Mevsim" options={seasonOptions} value={draft.season}
        onSelect={(season) => update({ season })} error={errors.season} disabled={busy}
      />
      <FormChoiceGroup
        label="Desen" options={printOptions} value={draft.hasPrint ?? false}
        onSelect={(hasPrint) => update({ hasPrint })} error={errors.hasPrint} disabled={busy}
      />
      <FormTextField
        label="Kullanım alanı (isteğe bağlı)"
        placeholder="Örn. Günlük, ofis, spor"
        value={draft.usage ?? ''}
        maxLength={50}
        onChangeText={(usage) => update({ usage })}
        error={errors.usage}
        disabled={busy}
      />
      <Button label={submitLabel} icon="check" onPress={save} busy={busy} />
    </View>
  );
}
