import { StyleSheet, View, type StyleProp, type ViewStyle } from 'react-native';
import Svg, { Circle, Defs, Ellipse, G, LinearGradient, Path, Rect, Stop } from 'react-native-svg';

import { colors, palette, portrait } from '@/design';
import type { PortraitSpec } from '@/domain';

interface Props {
  spec: PortraitSpec;
  /** Nombre de la persona (solo para la descripción accesible). */
  name: string;
  style?: StyleProp<ViewStyle>;
  radius?: number;
  /** `head` encuadra cara y hombros (avatares redondos); `full` muestra todo el retrato. */
  crop?: 'full' | 'head';
  testID?: string;
}

function pick<T>(list: readonly T[], index: number): T {
  const n = list.length;
  return list[((index % n) + n) % n] as T;
}

/** Círculos de pelo rizado alrededor de la cabeza. */
function curlCenters(): { x: number; y: number; r: number }[] {
  const out: { x: number; y: number; r: number }[] = [];
  for (let i = 0; i <= 8; i++) {
    const a = Math.PI + (Math.PI * i) / 8;
    out.push({ x: 150 + 64 * Math.cos(a), y: 158 + 70 * Math.sin(a), r: 24 });
  }
  out.push({ x: 92, y: 196, r: 20 }, { x: 208, y: 196, r: 20 });
  return out;
}
const CURLS = curlCenters();

/** Pelo trasero (detrás de cabeza y hombros). */
function BackHair({ hair, fill }: { hair: PortraitSpec['hair']; fill: string }) {
  switch (hair) {
    case 'long':
      return (
        <Path d="M92 150 C78 250 70 300 84 336 L216 336 C230 300 222 250 208 150 Z" fill={fill} />
      );
    case 'wavy':
      return (
        <Path
          d="M94 150 C80 210 98 240 86 290 Q100 312 114 292 Q128 312 142 292 L158 292 Q172 312 186 292 Q200 312 214 290 C202 240 220 210 206 150 Z"
          fill={fill}
        />
      );
    case 'bob':
      return (
        <Path
          d="M90 150 C82 200 84 236 100 250 Q150 262 200 250 C216 236 218 200 210 150 Z"
          fill={fill}
        />
      );
    case 'bun':
      return <Circle cx={150} cy={96} r={24} fill={fill} />;
    case 'curly':
      return (
        <G fill={fill}>
          {CURLS.map((c, i) => (
            <Circle key={i} cx={c.x} cy={c.y} r={c.r} />
          ))}
        </G>
      );
    default:
      return null;
  }
}

/** Pelo delantero (flequillo / parte superior). */
function FrontHair({ hair, fill }: { hair: PortraitSpec['hair']; fill: string }) {
  switch (hair) {
    case 'buzz':
      return (
        <Path
          d="M102 150 C98 110 128 98 150 98 C174 98 202 110 198 150 C190 128 172 120 150 120 C128 120 110 128 102 150 Z"
          fill={fill}
          opacity={0.92}
        />
      );
    case 'curly':
      return (
        <G fill={fill}>
          <Circle cx={118} cy={122} r={20} />
          <Circle cx={150} cy={110} r={22} />
          <Circle cx={182} cy={122} r={20} />
          <Circle cx={102} cy={146} r={14} />
          <Circle cx={198} cy={146} r={14} />
        </G>
      );
    case 'short':
      return (
        <Path
          d="M98 162 C94 104 132 88 152 88 C186 88 210 112 202 162 C196 140 184 128 166 124 C140 134 112 134 98 162 Z"
          fill={fill}
        />
      );
    default:
      return (
        <Path
          d="M98 166 C92 108 130 92 154 92 C188 92 212 112 202 166 C196 138 176 122 148 118 C124 128 106 142 98 166 Z"
          fill={fill}
        />
      );
  }
}

/** Retrato ilustrado ORIGINAL (marcador de posición hasta tener fotos sintéticas con licencia). */
export function Portrait({ spec, name, style, radius = 0, crop = 'full', testID }: Props) {
  const skin = pick(portrait.skin, spec.skin);
  const hairColor = pick(portrait.hair, spec.hairColor);
  const outfit = pick(portrait.outfit, spec.outfit);
  const [bgA, bgB] = pick(portrait.backdrop, spec.backdrop);
  const capColor = pick(portrait.outfit, spec.outfit + 2);
  const gradId = `pbg-${spec.backdrop}`;
  const mirror = spec.seed % 2 === 1;
  const smile = 8 + (spec.seed % 3) * 3;
  const cap = spec.accessory === 'cap';
  const accentDot = pick([colors.lime, colors.accent, colors.primary], spec.seed);

  return (
    <View
      accessible
      accessibilityRole="image"
      accessibilityLabel={`Retrato ilustrado ficticio de ${name}`}
      testID={testID}
      style={[styles.box, { borderRadius: radius }, style]}
    >
      <Svg
        width="100%"
        height="100%"
        viewBox={crop === 'head' ? '45 70 210 210' : '0 0 300 400'}
        preserveAspectRatio="xMidYMid slice"
      >
        <Defs>
          <LinearGradient id={gradId} x1="0" y1="0" x2="1" y2="1">
            <Stop offset="0" stopColor={bgA} />
            <Stop offset="1" stopColor={bgB} />
          </LinearGradient>
        </Defs>
        <Rect x={0} y={0} width={300} height={400} fill={`url(#${gradId})`} />
        <Circle cx={mirror ? 70 : 232} cy={96} r={74} fill={palette.white} opacity={0.2} />
        <Circle cx={mirror ? 244 : 50} cy={300} r={22} fill={accentDot} opacity={0.85} />

        <G transform={mirror ? 'translate(300 0) scale(-1 1)' : undefined}>
          <BackHair hair={spec.hair} fill={hairColor} />

          {/* Hombros y ropa */}
          <Path d="M20 400 C20 322 74 284 150 276 C226 284 280 322 280 400 Z" fill={outfit} />
          <Path
            d="M150 276 C226 284 280 322 280 400 L196 400 C196 340 180 300 150 276 Z"
            fill={palette.black}
            opacity={0.1}
          />
          {/* Cuello */}
          <Path d="M128 206 H172 V262 Q150 292 128 262 Z" fill={skin} />
          <Path
            d="M128 236 Q150 262 172 236 V262 Q150 292 128 262 Z"
            fill={palette.black}
            opacity={0.1}
          />
          <Path d="M112 280 Q150 336 188 280 Q150 262 112 280 Z" fill={skin} />

          {/* Orejas */}
          <Ellipse cx={99} cy={182} rx={9} ry={13} fill={skin} />
          <Ellipse cx={201} cy={182} rx={9} ry={13} fill={skin} />
          {spec.accessory === 'earrings' ? (
            <G fill={colors.lime}>
              <Circle cx={98} cy={202} r={5.5} />
              <Circle cx={202} cy={202} r={5.5} />
            </G>
          ) : null}

          {/* Cabeza */}
          <Ellipse cx={150} cy={170} rx={52} ry={62} fill={skin} />
          <Circle cx={118} cy={198} r={11} fill={colors.accent} opacity={0.16} />
          <Circle cx={182} cy={198} r={11} fill={colors.accent} opacity={0.16} />

          {/* Cara: trazos sencillos */}
          <G
            stroke={palette.ink900}
            strokeWidth={4}
            strokeLinecap="round"
            fill="none"
            opacity={0.88}
          >
            <Path d="M122 176 Q130 169 138 176" />
            <Path d="M162 176 Q170 169 178 176" />
            <Path d={`M138 ${210} Q150 ${210 + smile} 162 210`} strokeWidth={3.5} />
          </G>
          <Path
            d="M122 160 Q130 156 138 160 M162 160 Q170 156 178 160"
            stroke={hairColor}
            strokeWidth={3.5}
            strokeLinecap="round"
            fill="none"
          />
          <Path
            d="M150 182 Q145 194 152 195"
            stroke={palette.black}
            strokeWidth={2.5}
            strokeLinecap="round"
            fill="none"
            opacity={0.22}
          />

          {cap ? null : <FrontHair hair={spec.hair} fill={hairColor} />}

          {spec.accessory === 'glasses' ? (
            <G stroke={palette.ink900} strokeWidth={3.5} fill={palette.white} fillOpacity={0.18}>
              <Circle cx={130} cy={174} r={16} />
              <Circle cx={170} cy={174} r={16} />
              <Path d="M146 172 H154" fill="none" />
            </G>
          ) : null}

          {cap ? (
            <G>
              <Path d="M96 152 C96 90 204 90 204 152 Z" fill={capColor} />
              <Path d="M92 150 Q150 164 222 146 L222 158 Q150 176 92 160 Z" fill={capColor} />
              <Path
                d="M92 150 Q150 164 222 146 L222 158 Q150 176 92 160 Z"
                fill={palette.black}
                opacity={0.14}
              />
            </G>
          ) : null}
        </G>
      </Svg>
    </View>
  );
}

const styles = StyleSheet.create({
  box: { overflow: 'hidden', backgroundColor: colors.primarySoft },
});
