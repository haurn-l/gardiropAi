import Svg, { Path, Rect } from 'react-native-svg';

export function AssistantMark({ size = 32 }: { size?: number }) {
  return (
    <Svg width={size} height={size} viewBox="246 198 532 656" aria-hidden>
      <Rect x={272} y={224} width={480} height={564} rx={72} fill="#FFF5EF"
        stroke="#39251B" strokeWidth={26} />
      <Path d="M512 238V774M458 473V541M566 473V541M330 800V827M694 800V827"
        fill="none" stroke="#39251B" strokeWidth={26} strokeLinecap="round" />
    </Svg>
  );
}
