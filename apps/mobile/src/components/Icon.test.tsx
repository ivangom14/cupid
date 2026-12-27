import { render, screen } from '@testing-library/react-native';

import { Icon } from './Icon';
import { GLYPHS } from './iconPaths';

describe('Icon (juego propio)', () => {
  it('draws every named glyph with the rounded 24-px grid', async () => {
    for (const name of Object.keys(GLYPHS) as (keyof typeof GLYPHS)[]) {
      const glyph = GLYPHS[name];
      expect(glyph.paths.length + (('dots' in glyph && glyph.dots?.length) || 0)).toBeGreaterThan(
        0,
      );
      await render(<Icon name={name} />);
      expect(screen.getByTestId(`icon-${name}`, { includeHiddenElements: true })).toBeTruthy();
    }
  });

  it('fills the solid variant and keeps the outline variant hollow', async () => {
    type Node = { type: string; props: Record<string, unknown>; children?: Node[] | null };
    const paths = (n: Node | null): Node[] =>
      !n ? [] : [...(n.type === 'RNSVGPath' ? [n] : []), ...(n.children ?? []).flatMap(paths)];
    const filled = (tree: Node) =>
      paths(tree).filter((p) => JSON.stringify(p.props.fill) === JSON.stringify(p.props.stroke));
    const solid = await render(<Icon name="person" color="#123456" />);
    expect(filled(solid.toJSON() as Node)).toHaveLength(2);
    const outline = await render(<Icon name="person-outline" color="#123456" />);
    expect(filled(outline.toJSON() as Node)).toHaveLength(0);
  });
});
