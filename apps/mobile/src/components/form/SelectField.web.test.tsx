import type { ReactElement } from 'react';

import { NativeSelect } from './SelectField.web';

// `react-dom` no trae tipos en el proyecto (no se añaden dependencias): firma mínima.
// eslint-disable-next-line @typescript-eslint/no-require-imports
const { renderToStaticMarkup } = require('react-dom/server') as {
  renderToStaticMarkup: (element: ReactElement) => string;
};

// El archivo `.web` no se resuelve en Jest (plataforma nativa): se importa directamente y se
// renderiza el `<select>` a HTML para comprobar el control nativo que ve el navegador.
describe('SelectField (web)', () => {
  const options = [
    { value: '1', label: 'Enero' },
    { value: '3', label: 'Marzo', disabled: true },
  ];

  it('renders a native <select> with placeholder, options, accessible name and 16 px font', () => {
    const html = renderToStaticMarkup(
      <NativeSelect
        label="Mes"
        placeholder="Mes"
        value="1"
        options={options}
        onChange={jest.fn()}
        testID="web-month"
      />,
    );
    expect(html).toMatch(/^<select/);
    expect(html).toContain('aria-label="Mes"');
    expect(html).toContain('data-testid="web-month"');
    expect(html).toContain('font-size:16px');
    expect(html).toContain('<option value="" disabled="">Mes</option>');
    expect(html).toContain('Enero</option>');
    expect(html).toMatch(/<option value="3" disabled="">Marzo<\/option>/);
  });

  it('marks the invalid state and has no outline ring while untouched by keyboard', () => {
    const html = renderToStaticMarkup(
      <NativeSelect
        label="Día"
        placeholder="Día"
        value={null}
        options={options}
        onChange={jest.fn()}
        invalid
        testID="web-day"
      />,
    );
    expect(html).toContain('aria-invalid="true"');
    expect(html).toContain('outline:none');
    expect(html).not.toContain('outline-width');
  });
});
