import { useSyncExternalStore } from 'react';
import { fetchClothes } from '../../features/wardrobe/services/clothingApi';
import { fetchOutfits } from '../../features/outfits/services/outfitApi';
import { fetchProfile } from '../../features/profile/services/profileApi';
import type { AppState, Resource, ServerData } from './types';

let state: AppState = {
  clothes: [],
  outfits: [],
  preferences: { name: '', styles: [] },
  loaded: { clothes: false, outfits: false, preferences: false },
  errors: { clothes: null, outfits: null, preferences: null },
};
const listeners = new Set<() => void>();
const pending: Partial<Record<Resource, Promise<void>>> = {};
const loaders = { clothes: fetchClothes, outfits: fetchOutfits, preferences: fetchProfile };
export const getState = () => state;

function patchState(patch: Partial<AppState>) {
  state = { ...state, ...patch };
  listeners.forEach((notify) => notify());
}
function subscribe(notify: () => void) {
  listeners.add(notify);
  return () => {
    listeners.delete(notify);
  };
}
export function useStore<K extends keyof AppState>(key: K) {
  return useSyncExternalStore(
    subscribe,
    () => state[key],
    () => state[key],
  );
}

export function refresh(key: Resource, force = false): Promise<void> {
  const existing = pending[key];
  if (existing && !force) return existing;
  const read = Promise.resolve()
    .then<ServerData[Resource]>(() => loaders[key]())
    .then((data) => {
      if (pending[key] !== read) return;
      patchState({
        [key]: data,
        loaded: { ...state.loaded, [key]: true },
        errors: { ...state.errors, [key]: null },
      });
    })
    .catch((error: unknown) => {
      if (pending[key] === read)
        patchState({
          errors: {
            ...state.errors,
            [key]: error instanceof Error ? error.message : 'Veriler yüklenemedi.',
          },
        });
    })
    .finally(() => {
      if (pending[key] === read) delete pending[key];
    });
  pending[key] = read;
  return read;
}

export function applyChange<K extends Resource>(key: K, change: (data: ServerData[K]) => ServerData[K]) {
  // Yazmadan önce başlayan GET eski bir liste döndürebilir. Yalnızca o kaynağı tekrar oku.
  const reading = !!pending[key];
  if (reading) delete pending[key];
  patchState({ [key]: change(state[key]) });
  if (reading) void refresh(key);
}
