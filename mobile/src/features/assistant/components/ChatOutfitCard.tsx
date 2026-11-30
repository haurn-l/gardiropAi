import { Image } from 'expo-image';
import { StyleSheet, View } from 'react-native';
import { Icon, type IconName } from '../../../shared/ui/Icon';
import { Text } from '../../../shared/ui/Text';
import { GarmentImage } from '../../wardrobe/components/GarmentImage';
import { categories, type Clothing } from '../../wardrobe/model/types';
import { sampleLook, useChatHeading } from '../model/chatAssets';
import { chatColors } from '../model/chatTheme';
import type { OutfitPiece, OutfitSuggestion } from '../model/outfitReply';
import { ReplyEntrance } from './ReplyEntrance';

const icons: Partial<Record<Clothing['category'], IconName>> = {
  ALT_GIYIM: 'pants',
  AYAKKABI: 'shoe',
};
const thumbnail = 66;
const sampleOffset: Partial<Record<string, number>> = {
  'demo-shirt': 0.26,
  'demo-trousers': 0.50,
  'demo-shoes': 0.75,
};

export function ChatOutfitCard({ outfit, animate }: { outfit: OutfitSuggestion; animate: boolean }) {
  const heading = useChatHeading();
  return (
    <View style={styles.card}>
      <View style={styles.heading}>
        <Text variant="label" style={styles.source}>
          {outfit.sample ? 'Örnek kombin' : 'Gardırobundan'} · {outfit.pieceCount ?? outfit.pieces.length} parça
        </Text>
        <Text accessibilityRole="header" style={[styles.title, heading]}>{outfit.title}</Text>
      </View>
      {outfit.pieces.map((piece) => (
        <ReplyEntrance key={piece.id} animate={animate}>
          <View style={styles.row}>
            <PieceImage piece={piece} sample={outfit.sample} />
            <View style={styles.meta}>
              <Text style={styles.name}>{piece.name}</Text>
              {piece.category && <Text variant="caption" style={styles.category}>{categories[piece.category]}</Text>}
            </View>
          </View>
        </ReplyEntrance>
      ))}
    </View>
  );
}

function PieceImage({ piece, sample }: { piece: OutfitPiece; sample: boolean }) {
  const center = sample ? sampleOffset[piece.id] : undefined;
  if (center !== undefined) {
    const cropWidth = piece.id === 'demo-trousers' ? 50 : thumbnail;
    return (
      <View style={[styles.art, styles.sampleFrame]}>
        <View style={[styles.sampleCrop, { width: cropWidth }]}>
          <Image source={sampleLook} accessible={false} contentFit="fill"
            style={[styles.sample, { left: cropWidth / 2 - center * thumbnail * 3 }]} />
        </View>
      </View>
    );
  }
  if (piece.image) return <GarmentImage image={piece.image} label={piece.name} style={styles.art} />;
  return (
    <View style={[styles.art, styles.glyph]}>
      <Icon name={(piece.category && icons[piece.category]) || 'shirt'} size={27} color={chatColors.brand} />
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    backgroundColor: chatColors.surface, borderWidth: 1, borderColor: chatColors.border,
    borderRadius: 20, gap: 2, overflow: 'hidden', paddingVertical: 10, marginTop: 3,
  },
  heading: { paddingHorizontal: 13, paddingTop: 2, paddingBottom: 7, gap: 3 },
  title: { color: chatColors.ink, fontSize: 23, lineHeight: 28, letterSpacing: -0.25 },
  source: { color: chatColors.brand, lineHeight: 17 },
  row: {
    flexDirection: 'row', alignItems: 'center', gap: 12, marginHorizontal: 12,
    borderTopWidth: StyleSheet.hairlineWidth, borderColor: chatColors.border, paddingVertical: 8,
  },
  art: {
    width: thumbnail, height: thumbnail, borderRadius: 12, overflow: 'hidden',
    backgroundColor: '#F3E7D8',
  },
  sample: { position: 'absolute', top: 0, width: thumbnail * 3, height: thumbnail },
  sampleFrame: { alignItems: 'center', backgroundColor: '#F5E9D8' },
  sampleCrop: { height: thumbnail, overflow: 'hidden' },
  glyph: { alignItems: 'center', justifyContent: 'center', backgroundColor: chatColors.tint },
  meta: { flex: 1, gap: 2 },
  name: { color: chatColors.ink, fontSize: 14, lineHeight: 19, fontWeight: '600' },
  category: { color: chatColors.secondary },
});
