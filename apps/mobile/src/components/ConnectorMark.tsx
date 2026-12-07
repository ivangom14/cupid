import { View } from 'react-native';
import Svg, { Circle, G, Path } from 'react-native-svg';

import { colors } from '@/design';

import { arrowArc } from './arrowArc';

interface Props {
  /** Ancho en px (el alto es el 56 % del ancho). */
  size?: number;
  tone?: 'brand' | 'light';
  /** Dibuja los dos puntos (personas). Sin ellos solo se ve el arco con la flecha. */
  dots?: boolean;
}

/** Emblema: dos puntos unidos por el arco de una flecha. Une visualmente dos perfiles. */
export function ConnectorMark({ size = 96, tone = 'brand', dots = true }: Props) {
  const main = tone === 'brand' ? colors.primary : colors.onNight;
  const spark = tone === 'brand' ? colors.accent : colors.lime;
  const a = arrowArc(10, 38, 90, 36, 52, 8);
  return (
    <View aria-hidden>
      <Svg width={size} height={size * 0.56} viewBox="0 0 100 56">
        <G stroke={spark} strokeWidth={4} strokeLinecap="round" strokeLinejoin="round" fill="none">
          <Path d={a.arc} strokeDasharray={dots ? undefined : '1 8'} />
          <Path d={a.head} />
        </G>
        {dots ? (
          <>
            <Circle cx={10} cy={46} r={7.5} fill={main} />
            <Circle cx={90} cy={46} r={7.5} fill={spark} />
          </>
        ) : null}
      </Svg>
    </View>
  );
}
