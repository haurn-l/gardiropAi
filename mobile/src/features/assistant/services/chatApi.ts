import { api } from '../../../shared/api/server';
import { fetchClothes } from '../../wardrobe/services/clothingApi';
import type { ChatDetail, ChatDraft, ChatSummary, ChatTurn, DraftItem, TurnRequest } from '../model/chat';

const base = '/api/v1/chats';
export const listChats = () => api<ChatSummary[]>(`${base}/all`);
export const startChat = () => api<ChatDetail>(`${base}/start`, { method: 'POST', body: '{}' });

export async function loadChat(id: number) {
  const [chat, choices] = await Promise.all([api<ChatDetail>(`${base}/${id}`), fetchClothes('TEMIZ')]);
  return { chat, choices };
}

export function sendTurn(id: number, turn: TurnRequest) {
  return api<ChatTurn>(`${base}/${id}/turns`, {
    method: 'POST', body: JSON.stringify(turn), timeoutMs: 65000,
  });
}

export function saveDraft(id: number, version: number, items: DraftItem[]) {
  return api<ChatDraft>(`${base}/${id}/draft`, {
    method: 'PUT',
    body: JSON.stringify({ version, items }),
  });
}

export function confirmDraft(id: number, version: number) {
  return api<{ combineId: number }>(`${base}/${id}/draft/confirm`, {
    method: 'POST',
    body: JSON.stringify({ version }),
  });
}
