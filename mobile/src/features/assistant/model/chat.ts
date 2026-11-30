export type ChatSummary = { id: number; title: string; createdAt: string };
export type ChatMessage = { id: number; senderRole: string; content: string; createdAt: string };
export type DraftItem = { clothingItemId: number; locked: boolean };
export type ChatDraft = { version: number; items: DraftItem[]; savedCombineId: number | null };
export type ChatDetail = ChatSummary & { messages: ChatMessage[]; draft: ChatDraft };
export type TurnRequest = { requestId: string; version: number; content: string };
export type ChatWeather = { city: string; temperatureC: number; condition: string; source: string };
export type ChatTurn = {
  status: 'OUTFIT' | 'NEEDS_CLARIFICATION' | 'NO_FEASIBLE_OUTFIT' | 'SEARCH_LIMIT_REACHED';
  narrationStatus: string | null;
  weather: ChatWeather | null;
  chat: ChatDetail;
};
export type ChatStatus = 'sending' | 'thinking';
export const thinkingCycleMs = 3000;

export function togglePiece(items: DraftItem[], id: number): DraftItem[] {
  const existing = items.find((item) => item.clothingItemId === id);
  if (!existing) return [...items, { clothingItemId: id, locked: false }];
  if (existing.locked) return items;
  return items.filter((item) => item.clothingItemId !== id);
}

export function toggleLock(items: DraftItem[], id: number) {
  return items.map((item) => (item.clothingItemId === id ? { ...item, locked: !item.locked } : item));
}
