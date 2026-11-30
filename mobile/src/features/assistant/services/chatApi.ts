import { api } from '../../../shared/api/server';
import { fetchClothes } from '../../wardrobe/services/clothingApi';
import type { ChatDetail, ChatDraft, ChatSummary, ChatTurn, DraftItem, TurnRequest } from '../model/chat';
import { getReplySnapshot } from '../model/outfitHistory';
import { loadOutfitHistory, rememberOutfit } from './outfitHistoryStorage';

const base = '/api/v1/chats';
export const listChats = () => api<ChatSummary[]>(`${base}/all`);
export const startChat = () => api<ChatDetail>(`${base}/start`, { method: 'POST', body: '{}' });

export async function loadChat(id: number) {
  const [chat, wardrobe, outfitHistory] = await Promise.all([
    api<ChatDetail>(`${base}/${id}`), fetchClothes(), loadOutfitHistory(id),
  ]);
  return { chat, wardrobe, choices: wardrobe.filter(({ status }) => status === 'TEMIZ'), outfitHistory };
}

export async function sendTurn(id: number, request: TurnRequest) {
  const turn = await api<ChatTurn>(`${base}/${id}/turns`, {
    method: 'POST', body: JSON.stringify(request), timeoutMs: 65000,
  });
  const entry = getReplySnapshot(turn, request.content);
  if (entry) await rememberOutfit(id, entry.messageId, entry.snapshot);
  return turn;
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
