import type { Args, Schema } from './protocol'
import { obj } from './builders'

// Deliberately small JSON Schema subset used by Studio descriptors.
// No coercion, callbacks or remote refs.
export const objectSchema = (properties: Record<string, Schema> = {}, required = Object.keys(properties)) =>
  obj(properties, required)
const forbidden = new Set(['__proto__', 'constructor', 'prototype'])
function check(schema: Schema, value: unknown, path: string, depth: number) {
  function fail(message: string): never {
    throw Error(path + ' · ' + message)
  }
  if (depth > 32) fail('Nested input exceeds 32 levels')
  const type = value === null ? 'null' : Array.isArray(value) ? 'array' : typeof value
  if (!['number', 'string', 'boolean', 'array', 'object', 'null'].includes(type)) fail('Expected JSON')
  if (typeof value === 'number' && !Number.isFinite(value)) fail('Expected finite number')
  if (schema.type !== undefined) {
    const types = Array.isArray(schema.type) ? schema.type : [schema.type]
    if (!types.includes(type) && !(types.includes('integer') && Number.isSafeInteger(value)))
      fail('Expected ' + types.join(' | '))
  }
  if (Object.hasOwn(schema, 'const') && schema.const !== value) fail('Expected ' + schema.const)
  if (Array.isArray(schema.enum) && !schema.enum.includes(value)) fail('Choose ' + schema.enum.join(' | '))
  if (typeof value === 'number') {
    if (typeof schema.minimum === 'number' && value < schema.minimum) fail('Minimum ' + schema.minimum)
    if (typeof schema.maximum === 'number' && value > schema.maximum) fail('Maximum ' + schema.maximum)
    if (typeof schema.exclusiveMinimum === 'number' && value <= schema.exclusiveMinimum)
      fail('Must exceed ' + schema.exclusiveMinimum)
    if (typeof schema.exclusiveMaximum === 'number' && value >= schema.exclusiveMaximum)
      fail('Must be below ' + schema.exclusiveMaximum)
  }
  if (typeof value === 'string') {
    if (typeof schema.minLength === 'number' && value.length < schema.minLength) fail('Too short')
    if (typeof schema.maxLength === 'number' && value.length > schema.maxLength) fail('Too long')
    if (typeof schema.pattern === 'string' && !new RegExp(schema.pattern, 'u').test(value))
      fail('Invalid format')
  }
  if (Array.isArray(value)) {
    if (typeof schema.minItems === 'number' && value.length < schema.minItems)
      fail('Expected at least ' + schema.minItems + ' items')
    if (typeof schema.maxItems === 'number' && value.length > schema.maxItems)
      fail('Expected at most ' + schema.maxItems + ' items')
    for (let i = 0; i < value.length; i++)
      check((schema.items ?? {}) as Schema, value[i], path + '[' + i + ']', depth + 1)
    if (schema.uniqueItems && new Set(value.map((v) => JSON.stringify(v))).size !== value.length)
      fail('Duplicate items')
  } else if (value && typeof value === 'object') {
    if (![Object.prototype, null].includes(Object.getPrototypeOf(value))) fail('Expected plain JSON object')
    const properties = (schema.properties ?? {}) as Record<string, Schema>
    const keys = Object.keys(value)
    if (typeof schema.minProperties === 'number' && keys.length < schema.minProperties)
      fail('Missing required entries')
    if (typeof schema.maxProperties === 'number' && keys.length > schema.maxProperties)
      fail('Too many entries')
    if (Array.isArray(schema.required))
      for (const k of schema.required) if (!Object.hasOwn(value, k)) fail('Missing ' + k)
    for (const key of keys) {
      const known = Object.hasOwn(properties, key)
      const extra = schema.additionalProperties ?? schema.properties === undefined
      if (forbidden.has(key) || (!known && extra === false)) fail('Unsupported field ' + key)
      const spec = known ? properties[key] : typeof extra === 'object' ? (extra as Schema) : {}
      check(spec, (value as Args)[key], path + '.' + key, depth + 1)
    }
  }
  for (const kind of ['oneOf', 'anyOf']) {
    const variants = schema[kind]
    if (Array.isArray(variants)) {
      let matches = 0
      for (const variant of variants) {
        try {
          check(variant, value, path, depth + 1)
          matches++
        } catch {
          /* Another variant may match. */
        }
      }
      if (!matches || (kind === 'oneOf' && matches > 1)) fail('No unambiguous schema match')
    }
  }
}

export function validateArgs(schema: Schema, args: Args) {
  if (!args || typeof args !== 'object' || Array.isArray(args)) throw Error('Expected an argument object')
  check(schema, args, 'args', 0)
}
