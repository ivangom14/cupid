#!/usr/bin/env node
// Genera los contratos TypeScript de la app a partir de contracts/* (fuente: apps/api).
//   node scripts/generate-contracts.mjs          escribe src/contracts/*.generated.ts
//   node scripts/generate-contracts.mjs --check  sale con 1 si los archivos no están al día
// Sin dependencias. Soporta el subconjunto de OpenAPI 3.1 / JSON Schema que usa la API y
// LANZA un error ante cualquier construcción no soportada. La salida ya cumple Prettier
// (comillas simples, 2 espacios, punto y coma, ancho 100).
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const OPENAPI_PATH = resolve(HERE, '../../../contracts/openapi.json');
const CATALOG_PATH = resolve(HERE, '../../../contracts/profile-catalog.json');
const OUT_DIR = resolve(HERE, '../src/contracts');
const API_OUT = resolve(OUT_DIR, 'api.generated.ts');
const CATALOG_OUT = resolve(OUT_DIR, 'catalog.generated.ts');

const HEADER =
  '// Generado por scripts/generate-contracts.mjs a partir de contracts/*. No editar a mano.\n';
const WIDTH = 100;

// Palabras clave que no cambian el tipo TypeScript generado (se ignoran a propósito).
const IGNORED = new Set([
  'title',
  'description',
  'default',
  'examples',
  'example',
  'deprecated',
  'readOnly',
  'writeOnly',
  'minLength',
  'maxLength',
  'pattern',
  'minimum',
  'maximum',
  'exclusiveMinimum',
  'exclusiveMaximum',
  'multipleOf',
  'minItems',
  'maxItems',
  'uniqueItems',
  'minProperties',
  'maxProperties',
]);
const KNOWN_FORMATS = new Set(['date', 'date-time', 'uuid', 'uri', 'email']);
const IDENTIFIER = /^[A-Za-z_$][A-Za-z0-9_$]*$/;

function fail(path, message) {
  throw new Error(`generate-contracts: ${path}: ${message}`);
}

function quote(value) {
  const singles = (value.match(/'/g) ?? []).length;
  const doubles = (value.match(/"/g) ?? []).length;
  const escaped = value.replace(/\\/g, '\\\\').replace(/\n/g, '\\n');
  if (singles > doubles) return `"${escaped.replace(/"/g, '\\"')}"`;
  return `'${escaped.replace(/'/g, "\\'")}'`;
}

const literal = (value, path) => {
  if (typeof value === 'string') return quote(value);
  if (typeof value === 'number' || typeof value === 'boolean') return String(value);
  if (value === null) return 'null';
  return fail(path, `unsupported literal ${JSON.stringify(value)}`);
};

const propertyKey = (name) => (IDENTIFIER.test(name) ? name : quote(name));

function checkKeywords(schema, allowed, path) {
  for (const key of Object.keys(schema)) {
    if (!allowed.has(key) && !IGNORED.has(key)) {
      fail(path, `unsupported schema keyword "${key}"`);
    }
  }
}

function refName(ref, path) {
  const match = /^#\/components\/schemas\/([A-Za-z0-9_.-]+)$/.exec(ref);
  if (!match) fail(path, `unsupported $ref "${ref}"`);
  const name = match[1];
  if (!IDENTIFIER.test(name)) fail(path, `schema name "${name}" is not a valid identifier`);
  return name;
}

const wrapForArray = (type) => (/[|&]/.test(type) ? `(${type})` : type);

/** Devuelve el texto TypeScript de un schema. `indent` = nivel actual (para objetos en línea). */
function render(schema, path, indent) {
  if (typeof schema !== 'object' || schema === null || Array.isArray(schema)) {
    fail(path, 'schema must be an object');
  }
  if ('$ref' in schema) {
    checkKeywords(schema, new Set(['$ref']), path);
    return refName(schema.$ref, path);
  }
  if ('anyOf' in schema) {
    checkKeywords(schema, new Set(['anyOf']), path);
    if (!Array.isArray(schema.anyOf) || schema.anyOf.length === 0) fail(path, 'empty anyOf');
    const members = [];
    schema.anyOf.forEach((member, i) => {
      const text = render(member, `${path}.anyOf[${i}]`, indent);
      if (!members.includes(text)) members.push(text);
    });
    return members.join(' | ');
  }
  if ('const' in schema) {
    checkKeywords(schema, new Set(['const', 'type']), path);
    return literal(schema.const, path);
  }
  if ('enum' in schema) {
    checkKeywords(schema, new Set(['enum', 'type']), path);
    if (!Array.isArray(schema.enum) || schema.enum.length === 0) fail(path, 'empty enum');
    return schema.enum.map((v) => literal(v, path)).join(' | ');
  }
  const type = schema.type;
  if (typeof type !== 'string') fail(path, 'missing or unsupported "type"');
  switch (type) {
    case 'string': {
      checkKeywords(schema, new Set(['type', 'format']), path);
      if ('format' in schema && !KNOWN_FORMATS.has(schema.format)) {
        fail(path, `unsupported string format "${schema.format}"`);
      }
      return 'string';
    }
    case 'integer':
    case 'number':
      checkKeywords(schema, new Set(['type', 'format']), path);
      return 'number';
    case 'boolean':
      checkKeywords(schema, new Set(['type']), path);
      return 'boolean';
    case 'null':
      checkKeywords(schema, new Set(['type']), path);
      return 'null';
    case 'array': {
      checkKeywords(schema, new Set(['type', 'items']), path);
      if (!schema.items) fail(path, 'array without "items"');
      return `${wrapForArray(render(schema.items, `${path}.items`, indent))}[]`;
    }
    case 'object': {
      checkKeywords(
        schema,
        new Set(['type', 'properties', 'required', 'additionalProperties']),
        path,
      );
      const members = objectMembers(schema, path, indent + 1);
      if (members.length === 0) return 'Record<string, unknown>';
      const pad = '  '.repeat(indent + 1);
      return `{\n${members.map((m) => `${pad}${m};`).join('\n')}\n${'  '.repeat(indent)}}`;
    }
    default:
      return fail(path, `unsupported type "${type}"`);
  }
}

function objectMembers(schema, path, indent) {
  const required = new Set(schema.required ?? []);
  const properties = schema.properties ?? {};
  for (const name of required) {
    if (!(name in properties)) fail(path, `required property "${name}" is not declared`);
  }
  const members = Object.entries(properties).map(([name, value]) => {
    const optional = required.has(name) ? '' : '?';
    return `${propertyKey(name)}${optional}: ${render(value, `${path}.${name}`, indent)}`;
  });
  const extra = schema.additionalProperties;
  if (extra === true) members.push('[key: string]: unknown');
  else if (extra && typeof extra === 'object') {
    members.push(`[key: string]: ${render(extra, `${path}.additionalProperties`, indent)}`);
  } else if (extra !== undefined && extra !== false) {
    fail(path, 'unsupported additionalProperties');
  }
  return members;
}

function jsDoc(description) {
  if (typeof description !== 'string' || description.trim() === '') return '';
  const text = description.replace(/\s+/g, ' ').replace(/\*\//g, '* /').trim();
  return `/** ${text} */\n`;
}

function renderDeclaration(name, schema) {
  const path = `components.schemas.${name}`;
  if (!IDENTIFIER.test(name)) fail(path, 'schema name is not a valid identifier');
  const doc = jsDoc(schema.description);
  const isPlainObject =
    schema.type === 'object' &&
    !('anyOf' in schema) &&
    !('$ref' in schema) &&
    typeof schema.additionalProperties !== 'object' &&
    schema.additionalProperties !== true;
  if (isPlainObject) {
    checkKeywords(
      schema,
      new Set(['type', 'properties', 'required', 'additionalProperties']),
      path,
    );
    const members = objectMembers(schema, path, 1);
    if (members.length > 0) {
      return `${doc}export interface ${name} {\n${members.map((m) => `  ${m};`).join('\n')}\n}\n`;
    }
  }
  const body = render(schema, path, 0);
  const oneLine = `export type ${name} = ${body};`;
  if (!body.includes('\n') && oneLine.length <= WIDTH) return `${doc}${oneLine}\n`;
  if (body.includes('\n')) return `${doc}${oneLine}\n`;
  const members = body.split(' | ');
  // Prettier: si la unión cabe en una línea sangrada, va tras el `=`; si no, un miembro por línea.
  if (`  ${body};`.length <= WIDTH) return `${doc}export type ${name} =\n  ${body};\n`;
  return `${doc}export type ${name} =\n${members.map((m) => `  | ${m}`).join('\n')};\n`;
}

function assertWidth(file, text) {
  text.split('\n').forEach((line, i) => {
    if (line.length > WIDTH && !line.trimStart().startsWith('/**')) {
      fail(`${file}:${i + 1}`, `line exceeds ${WIDTH} columns; the generator cannot wrap it`);
    }
  });
}

export function generateApi(openapi) {
  const schemas = openapi?.components?.schemas;
  if (typeof schemas !== 'object' || schemas === null) {
    fail('openapi.json', 'components.schemas is missing');
  }
  const blocks = Object.entries(schemas).map(([name, schema]) => renderDeclaration(name, schema));
  const text = `${HEADER}\n${blocks.join('\n')}`;
  assertWidth('api.generated.ts', text);
  return text;
}

function renderValue(value, indent, prefixLength, path) {
  if (value === null) return 'null';
  if (typeof value === 'string') return quote(value);
  if (typeof value === 'number' || typeof value === 'boolean') return String(value);
  const pad = '  '.repeat(indent + 1);
  const close = '  '.repeat(indent);
  if (Array.isArray(value)) {
    if (value.length === 0) return '[]';
    const complex = value.some((v) => typeof v === 'object' && v !== null);
    if (!complex) {
      const items = value.map((v, i) => renderValue(v, indent + 1, 0, `${path}[${i}]`));
      const oneLine = `[${items.join(', ')}]`;
      const numeric = value.every((v) => typeof v === 'number');
      if (prefixLength + oneLine.length + 1 <= WIDTH) return oneLine;
      if (numeric) fail(path, 'long numeric arrays are not supported (Prettier uses fill)');
      return `[\n${items.map((item) => `${pad}${item},`).join('\n')}\n${close}]`;
    }
    const items = value.map(
      (v, i) => `${pad}${renderValue(v, indent + 1, pad.length, `${path}[${i}]`)},`,
    );
    return `[\n${items.join('\n')}\n${close}]`;
  }
  if (typeof value === 'object') {
    const entries = Object.entries(value);
    if (entries.length === 0) return '{}';
    const lines = entries.map(([key, v]) => {
      const head = `${pad}${propertyKey(key)}: `;
      return `${head}${renderValue(v, indent + 1, head.length, `${path}.${key}`)},`;
    });
    return `{\n${lines.join('\n')}\n${close}}`;
  }
  return fail(path, `unsupported value ${String(value)}`);
}

export function generateCatalog(catalog) {
  const body = renderValue(catalog, 0, 'export const PROFILE_CATALOG = '.length, 'catalog');
  const text =
    `${HEADER}\n` +
    `import type { ProfileCatalog } from './api.generated';\n` +
    `import type { DeepReadonly } from './deepReadonly';\n\n` +
    `export const PROFILE_CATALOG = ${body} as const satisfies DeepReadonly<ProfileCatalog>;\n`;
  assertWidth('catalog.generated.ts', text);
  return text;
}

function readJson(path) {
  if (!existsSync(path)) fail(path, 'file not found. Run `make contracts` first.');
  return JSON.parse(readFileSync(path, 'utf8'));
}

function main() {
  const check = process.argv.includes('--check');
  const outputs = [
    [API_OUT, generateApi(readJson(OPENAPI_PATH))],
    [CATALOG_OUT, generateCatalog(readJson(CATALOG_PATH))],
  ];
  if (check) {
    const stale = outputs.filter(
      ([path, text]) => !existsSync(path) || readFileSync(path, 'utf8') !== text,
    );
    if (stale.length > 0) {
      console.error(
        `Contratos desactualizados: ${stale.map(([p]) => p).join(', ')}\n` +
          'Ejecuta: npm run contracts:generate',
      );
      process.exit(1);
    }
    console.log('Contratos al día.');
    return;
  }
  mkdirSync(OUT_DIR, { recursive: true });
  for (const [path, text] of outputs) writeFileSync(path, text);
  console.log(`Generado: ${outputs.map(([p]) => p).join(', ')}`);
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main();
}
