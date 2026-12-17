import assert from 'node:assert/strict';
import test from 'node:test';
import { z } from 'zod';
import { allTools } from './tools/index.js';
import { zodToJsonSchema } from './zod-to-json-schema.js';

test('every registered MCP tool advertises an object input schema', () => {
  for (const tool of allTools) {
    const schema = zodToJsonSchema(tool.inputSchema);
    assert.equal(schema.type, 'object', tool.name);
    assert.ok(schema.properties, tool.name);
  }
});

test('tool input requires identifiers but allows omitted defaults and optional fields', () => {
  const schema = zodToJsonSchema(z.object({
    id: z.string().uuid(),
    limit: z.number().int().default(10),
    tags: z.array(z.string()).optional(),
  }).strict());

  assert.deepEqual(schema.required, ['id']);
  assert.equal(schema.additionalProperties, false);
  const properties = schema.properties as Record<string, Record<string, unknown>>;
  assert.equal(properties.id?.format, 'uuid');
  assert.equal(properties.limit?.type, 'integer');
  assert.equal(properties.limit?.default, 10);
  assert.equal(properties.tags?.type, 'array');
  assert.deepEqual(properties.tags?.items, { type: 'string' });
});
