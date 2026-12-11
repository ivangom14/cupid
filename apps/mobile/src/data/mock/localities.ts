// Municipios de la demo: lista local reducida (grandes ciudades, por población) con su código INE
// real de 5 dígitos. En cuentas el catálogo completo lo sirve la API (`/catalog/localities`).
import type { LocalityOption } from '@/domain/profile';

export const MOCK_LOCALITIES: readonly LocalityOption[] = [
  { id: '28079', name: 'Madrid', province: 'Madrid' },
  { id: '08019', name: 'Barcelona', province: 'Barcelona' },
  { id: '46250', name: 'Valencia', province: 'Valencia' },
  { id: '41091', name: 'Sevilla', province: 'Sevilla' },
  { id: '50297', name: 'Zaragoza', province: 'Zaragoza' },
  { id: '29067', name: 'Málaga', province: 'Málaga' },
  { id: '30030', name: 'Murcia', province: 'Murcia' },
  { id: '07040', name: 'Palma', province: 'Illes Balears' },
  { id: '35016', name: 'Las Palmas de Gran Canaria', province: 'Las Palmas' },
  { id: '48020', name: 'Bilbao', province: 'Bizkaia' },
  { id: '03014', name: 'Alicante', province: 'Alicante' },
  { id: '14021', name: 'Córdoba', province: 'Córdoba' },
  { id: '47186', name: 'Valladolid', province: 'Valladolid' },
  { id: '36057', name: 'Vigo', province: 'Pontevedra' },
  { id: '33024', name: 'Gijón', province: 'Asturias' },
  { id: '08101', name: "L'Hospitalet de Llobregat", province: 'Barcelona' },
  { id: '15030', name: 'A Coruña', province: 'A Coruña' },
  { id: '01059', name: 'Vitoria-Gasteiz', province: 'Álava' },
  { id: '18087', name: 'Granada', province: 'Granada' },
  { id: '03065', name: 'Elche', province: 'Alicante' },
  { id: '33044', name: 'Oviedo', province: 'Asturias' },
  { id: '08015', name: 'Badalona', province: 'Barcelona' },
  { id: '30016', name: 'Cartagena', province: 'Murcia' },
  { id: '08279', name: 'Terrassa', province: 'Barcelona' },
  { id: '11020', name: 'Jerez de la Frontera', province: 'Cádiz' },
  { id: '08187', name: 'Sabadell', province: 'Barcelona' },
  { id: '28092', name: 'Móstoles', province: 'Madrid' },
  { id: '38038', name: 'Santa Cruz de Tenerife', province: 'Santa Cruz de Tenerife' },
  { id: '31201', name: 'Pamplona', province: 'Navarra' },
  { id: '04013', name: 'Almería', province: 'Almería' },
  { id: '28005', name: 'Alcalá de Henares', province: 'Madrid' },
  { id: '28058', name: 'Fuenlabrada', province: 'Madrid' },
  { id: '28074', name: 'Leganés', province: 'Madrid' },
  { id: '20069', name: 'San Sebastián', province: 'Gipuzkoa' },
  { id: '28065', name: 'Getafe', province: 'Madrid' },
  { id: '09059', name: 'Burgos', province: 'Burgos' },
  { id: '02003', name: 'Albacete', province: 'Albacete' },
  { id: '39075', name: 'Santander', province: 'Cantabria' },
  { id: '12040', name: 'Castellón de la Plana', province: 'Castellón' },
  { id: '26089', name: 'Logroño', province: 'La Rioja' },
  { id: '06015', name: 'Badajoz', province: 'Badajoz' },
  { id: '37274', name: 'Salamanca', province: 'Salamanca' },
  { id: '21041', name: 'Huelva', province: 'Huelva' },
  { id: '24089', name: 'León', province: 'León' },
  { id: '43148', name: 'Tarragona', province: 'Tarragona' },
  { id: '11012', name: 'Cádiz', province: 'Cádiz' },
  { id: '25120', name: 'Lleida', province: 'Lleida' },
  { id: '17079', name: 'Girona', province: 'Girona' },
  { id: '45168', name: 'Toledo', province: 'Toledo' },
];

const fold = (text: string) => text.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();

/** Búsqueda por prefijo sin tildes (≥ 2 caracteres), por orden de población, máximo 20. */
export function searchMockLocalities(query: string): LocalityOption[] {
  const q = fold(query.trim());
  if ([...q].length < 2) return [];
  return MOCK_LOCALITIES.filter((l) => fold(l.name).startsWith(q))
    .slice(0, 20)
    .map((l) => ({ ...l }));
}
