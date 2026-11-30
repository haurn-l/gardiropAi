import { requestJson, type ApiRequest } from './client';

export const apiUrl = process.env.EXPO_PUBLIC_API_URL?.trim() ?? '';
export const userId = Number(process.env.EXPO_PUBLIC_USER_ID ?? 1);

export function api<T>(path: string, init?: ApiRequest) {
  if (!apiUrl) throw new Error('Sunucu adresi yapılandırılmadı (EXPO_PUBLIC_API_URL).');
  return requestJson<T>(apiUrl, path, init);
}
