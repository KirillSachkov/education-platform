import { z } from 'zod';

export function zodToJsonSchema(schema: z.ZodType): Record<string, unknown> {
  // MCP describes arguments before parsing, so fields with defaults can be omitted.
  return z.toJSONSchema(schema, { io: 'input', target: 'draft-7' });
}
