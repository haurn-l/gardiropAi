import type { Clothing } from '../../wardrobe/model/types';
import { thinkingCycleMs } from './chat';
import { selectEligibleWardrobe } from './chatHelpers';
import type { OutfitPiece, OutfitSuggestion } from './outfitReply';

type OutfitPieces = [OutfitPiece, OutfitPiece, ...OutfitPiece[]];

export const chatDemoEnabled = process.env.EXPO_PUBLIC_CHAT_DEMO === '1';
export const demoReplyDelay = thinkingCycleMs + 200;

const samplePieces: OutfitPieces = [
  { id: 'demo-shirt', name: 'Krem pamuklu gömlek', category: 'UST_GIYIM', image: '' },
  { id: 'demo-trousers', name: 'Füme düz pantolon', category: 'ALT_GIYIM', image: '' },
  { id: 'demo-shoes', name: 'Beyaz sneaker', category: 'AYAKKABI', image: '' },
];

export function suggestDemoOutfit(prompt: string, wardrobe: Clothing[]): OutfitSuggestion {
  const query = prompt.toLocaleLowerCase('tr-TR');
  const clean = selectEligibleWardrobe(wardrobe);
  const preferred = clean.find((item) => query.includes(item.name.toLocaleLowerCase('tr-TR')));
  const pick = (category: Clothing['category']) =>
    preferred?.category === category ? preferred : clean.find((item) => item.category === category);
  const title = /ofis|işe|toplantı/.test(query) ? 'Ofise uygun kombin' : 'Günlük kombin';
  const top = pick('UST_GIYIM');
  const bottom = pick('ALT_GIYIM');
  if (!top || !bottom) return { title, pieces: samplePieces, sample: true };

  const extras = [pick('AYAKKABI'), pick('DIS_GIYIM')].filter((item) => item !== undefined);
  return { title, pieces: [top, bottom, ...extras], sample: false };
}
