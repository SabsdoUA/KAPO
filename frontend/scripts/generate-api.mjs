import { readFile, writeFile } from 'node:fs/promises';
import { fileURLToPath, URL } from 'node:url';
import process from 'node:process';
import { format, resolveConfig } from 'prettier';

// The contract uses JSON syntax, which is valid YAML 1.2.
const source = new URL(
  '../../packages/contracts/http/openapi.yaml',
  import.meta.url,
);
const output = new URL('../src/app/api/generated.ts', import.meta.url);
const api = JSON.parse(await readFile(source, 'utf8'));
if (
  api.servers.length !== 1 ||
  api.servers[0].url !== '/api/v1' ||
  Object.keys(api.paths).some((path) =>
    /^\/(internal|integrations)(\/|$)/.test(path),
  )
) {
  throw new Error('Expected only public API paths');
}
const schemas = api.components.schemas;
const prefix = '#/components/schemas/';

function typeOf(schema) {
  if (schema === false) return 'never';
  if (schema.anyOf) return '(' + schema.anyOf.map(typeOf).join(' | ') + ')';
  if (schema.$ref) {
    const name = schema.$ref.slice(prefix.length);
    if (!schema.$ref.startsWith(prefix) || !Object.hasOwn(schemas, name)) {
      throw new Error('Unresolved schema reference: ' + schema.$ref);
    }
    return name;
  }
  if ('const' in schema) return JSON.stringify(schema.const);
  if (schema.enum)
    return schema.enum.map((value) => JSON.stringify(value)).join(' | ');
  for (const [keyword, joiner] of [
    ['oneOf', ' | '],
    ['allOf', ' & '],
  ]) {
    if (schema[keyword])
      return '(' + schema[keyword].map(typeOf).join(joiner) + ')';
  }
  // TypeScript cannot represent the complement of a string literal in an open string.
  if (schema.not && Object.keys(schema).length === 1) return 'unknown';
  switch (schema.type) {
    case 'object': {
      if (!schema.properties) return 'Record<string, unknown>';
      const fields = Object.entries(schema.properties).map(([key, value]) => {
        const optional = schema.required?.includes(key) ? '' : '?';
        return JSON.stringify(key) + optional + ': ' + typeOf(value);
      });
      return '{' + fields.join('; ') + '}';
    }
    case 'array':
      return 'Array<' + typeOf(schema.items) + '>';
    case 'integer':
    case 'number':
      return 'number';
    case 'null':
    case 'boolean':
      return schema.type;
    case 'string':
      return schema.format === 'binary' ? 'Blob' : 'string';
    default:
      throw new Error('Unsupported contract type: ' + JSON.stringify(schema));
  }
}

function component(entry, group) {
  if (!entry.$ref) return entry;
  const prefix = '#/components/' + group + '/';
  const target = api.components[group]?.[entry.$ref.slice(prefix.length)];
  if (!entry.$ref.startsWith(prefix) || !target) {
    throw new Error('Unresolved component: ' + entry.$ref);
  }
  return target;
}

function payloadSchema(content = {}) {
  return (
    content['application/json']?.schema ??
    Object.values(content).find((media) => media.schema?.format === 'binary')
      ?.schema
  );
}

const lines = [
  '// Generated from packages/contracts/http/openapi.yaml by npm run api:generate.',
];
for (const [name, schema] of Object.entries(schemas)) {
  lines.push('export type ' + name + ' = ' + typeOf(schema) + ';');
}
lines.push('export interface ApiOperations {');
for (const [path, methods] of Object.entries(api.paths)) {
  for (const [method, op] of Object.entries(methods)) {
    const body = payloadSchema(op.requestBody?.content);
    const responseTypes = Object.entries(op.responses).map(([code, entry]) => {
      const response = component(entry, 'responses');
      const schema = payloadSchema(response.content);
      return JSON.stringify(code) + ': ' + (schema ? typeOf(schema) : 'void');
    });
    const parameters = (op.parameters ?? []).map((entry) =>
      component(entry, 'parameters'),
    );
    const requestParameters = ['path', 'header', 'query'].map((location) => {
      const fields = parameters
        .filter((entry) => entry.in === location)
        .map(
          (entry) =>
            JSON.stringify(entry.name) +
            (entry.required ? '' : '?') +
            ': ' +
            typeOf(entry.schema),
        );
      return (
        location +
        'Parameters: ' +
        (fields.length ? '{' + fields.join(';') + '}' : 'never')
      );
    });
    lines.push(
      op.operationId +
        ': { method: ' +
        JSON.stringify(method.toUpperCase()) +
        '; path: ' +
        JSON.stringify(path) +
        '; body: ' +
        (body ? typeOf(body) : 'never') +
        '; ' +
        requestParameters.join(';') +
        '; responses: {' +
        responseTypes.join(';') +
        '} };',
    );
  }
}
lines.push('}');
const generated = await format(lines.join('\n'), {
  ...(await resolveConfig(fileURLToPath(output))),
  parser: 'typescript',
});
if (process.argv.includes('--check')) {
  if ((await readFile(output, 'utf8')).replaceAll('\r\n', '\n') !== generated) {
    throw new Error('Stale API types. Run npm run api:generate in frontend.');
  }
} else {
  await writeFile(output, generated);
}
