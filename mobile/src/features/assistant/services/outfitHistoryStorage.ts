import AsyncStorage from '@react-native-async-storage/async-storage';
import { apiUrl, userId } from '../../../shared/api/server';
import type { OutfitHistory, OutfitSnapshot } from '../model/outfitHistory';

const writes = new Map<string, Promise<void>>();
const storageKey = (id: number) => `gardiropai:outfit-history:${apiUrl}:${userId}:${id}`;

function isSnapshot(value: unknown): value is OutfitSnapshot {
  if (!value || typeof value !== 'object') return false;
  const { version, itemIds } = value as Partial<OutfitSnapshot>;
  return Number.isSafeInteger(version) && Number(version) >= 0 && Array.isArray(itemIds)
    && itemIds.length > 0 && itemIds.every((id) => Number.isSafeInteger(id) && id > 0);
}

async function read(key: string): Promise<OutfitHistory> {
  try {
    const stored = await AsyncStorage.getItem(key);
    const value: unknown = stored ? JSON.parse(stored) : null;
    if (!value || typeof value !== 'object' || Array.isArray(value)) return {};
    return Object.fromEntries(Object.entries(value).filter(([id, snapshot]) => /^\d+$/.test(id) && isSnapshot(snapshot)));
  } catch {
    return {};
  }
}

export async function loadOutfitHistory(id: number) {
  const key = storageKey(id);
  await writes.get(key);
  return read(key);
}

export function rememberOutfit(id: number, messageId: number, snapshot: OutfitSnapshot): Promise<void> {
  const key = storageKey(id);
  const write = (writes.get(key) ?? Promise.resolve()).then(async () => {
    const history = await read(key);
    await AsyncStorage.setItem(key, JSON.stringify({ ...history, [messageId]: snapshot }));
  }).catch(() => undefined).finally(() => {
    if (writes.get(key) === write) writes.delete(key);
  });
  writes.set(key, write);
  return write;
}
