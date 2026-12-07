/**
 * Geometría de la «flecha de cupido»: un arco cuadrático entre dos puntos que termina en una punta.
 * Compartida por Logo y ConnectorMark.
 */
export interface ArrowArc {
  /** Trazo del arco. */
  arc: string;
  /** Trazo de la punta de flecha (dos alas en V). */
  head: string;
}

export function arrowArc(
  x1: number,
  y1: number,
  x2: number,
  y2: number,
  lift: number,
  headLen = 7,
): ArrowArc {
  const cx = (x1 + x2) / 2;
  const cy = Math.min(y1, y2) - lift;
  const ang = Math.atan2(y2 - cy, x2 - cx);
  const spread = Math.PI / 6;
  const wing = (s: number) =>
    `${(x2 - headLen * Math.cos(ang + s)).toFixed(2)} ${(y2 - headLen * Math.sin(ang + s)).toFixed(2)}`;
  return {
    arc: `M${x1} ${y1} Q${cx} ${cy} ${x2} ${y2}`,
    head: `M${wing(spread)} L${x2} ${y2} L${wing(-spread)}`,
  };
}
