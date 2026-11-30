import { getState, refresh } from './store';
import type { Resource } from './types';

export function screenResource(path: string): Resource | undefined {
  const section = path.split('/')[1];
  switch (section) {
    case '':
    case 'item':
    case 'edit':
    case 'connection':
    case 'new-outfit':
      return 'clothes';
    case 'outfits':
    case 'outfit':
      return 'outfits';
    case 'profile':
    case 'onboarding':
      return 'preferences';
  }
}

export function openScreen(key: Resource | undefined) {
  if (!key || (key === 'preferences' && getState().loaded.preferences)) return;
  void refresh(key);
}
