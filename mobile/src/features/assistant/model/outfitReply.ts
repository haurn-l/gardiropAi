import type { Clothing } from '../../wardrobe/model/types';
import type { ChatMessage } from './chat';

export type OutfitPiece = Pick<Clothing, 'id' | 'name' | 'image'> & { category?: Clothing['category'] };
export type OutfitSuggestion = { title: string; pieces: OutfitPiece[]; sample: boolean; pieceCount?: number };
export type ThreadMessage = ChatMessage & { outfit?: OutfitSuggestion; streaming?: boolean };
export type ActiveOutfitActions = {
  messageId: number;
  saved: boolean;
  disabled: boolean;
  onSave: () => void;
};

type ReplyEvent =
  | { type: 'piece'; piece: OutfitPiece }
  | { type: 'text'; delta: string }
  | { type: 'done' };

type ReplyStep = { after: number; event: ReplyEvent };
const pieceDelayMs = 380;
const textDelayMs = 54;

export function createReplySteps(outfit: OutfitSuggestion | undefined, text: string): ReplyStep[] {
  const pieces: ReplyStep[] = (outfit?.pieces ?? []).map((piece, index) => ({
    after: index === 0 ? 0 : pieceDelayMs,
    event: { type: 'piece', piece },
  }));
  // Boşlukları koru. Gerçek modelden gelen parçalar da aynı text olayına aktarılabilir.
  const tokens = text.match(/\s*\S+|\s+$/gu) ?? [];
  const words: ReplyStep[] = tokens.map((delta, index) => ({
    after: index === 0 && pieces.length ? 330 : textDelayMs,
    event: { type: 'text', delta },
  }));
  return [...pieces, ...words, { after: 115, event: { type: 'done' } }];
}

export function applyReplyEvent(message: ThreadMessage, event: ReplyEvent): ThreadMessage {
  if (!message.streaming) return message;
  switch (event.type) {
    case 'piece':
      if (!message.outfit || message.outfit.pieces.some((piece) => piece.id === event.piece.id)) return message;
      return { ...message, outfit: { ...message.outfit, pieces: [...message.outfit.pieces, event.piece] } };
    case 'text':
      return { ...message, content: message.content + event.delta };
    case 'done':
      return { ...message, streaming: false };
  }
}
