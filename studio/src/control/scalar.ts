/** Scalar arithmetic over named numeric columns. This accepts no statements,
 * property access, executable source, imports, loops or ambient identifiers. */
type Row = Record<string, number | null>
type Read = (row: Row) => number
const unary = {
  abs: Math.abs,
  sqrt: Math.sqrt,
  log10: Math.log10,
  ln: Math.log,
  exp: Math.exp,
  sin: Math.sin,
  cos: Math.cos,
  tan: Math.tan,
  asin: Math.asin,
  acos: Math.acos,
  atan: Math.atan,
}
const binary = { min: Math.min, max: Math.max, pow: Math.pow, hypot: Math.hypot, atan2: Math.atan2 }
const constants = { pi: Math.PI, c: 299792458 }
export const arithmetic = {
  operators: ['+', '-', '*', '/', '^', '( )'],
  unary: Object.keys(unary),
  binary: Object.keys(binary),
  constants,
}

export function expression(source: string, fields: readonly string[]) {
  const tokens =
    source.match(/(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?|[A-Za-z_][A-Za-z_0-9]*|\*\*|\S/g) ?? []
  if (!tokens.length || tokens.length > 128)
    throw Error('Use 1–128 arithmetic tokens per expression · 每个表达式须含 1 至 128 个运算单元')
  let at = 0
  const accept = (s: string) => tokens[at] === s && ++at
  function fail(hint: string): never {
    throw Error(
      'Invalid expression at token ' +
        (at + 1) +
        ' · ' +
        hint +
        ' · Use analysis_columns to inspect the numeric vocabulary.',
    )
  }
  function close() {
    if (!accept(')')) fail('Expected )')
  }
  function primary(depth: number): Read {
    if (depth > 24) fail('Too many nested operations')
    if (accept('(')) {
      const read = parse(0, depth + 1)
      close()
      return read
    }
    if (accept('-')) {
      const term = parse(3, depth + 1)
      return (row) => -term(row)
    }
    if (accept('+')) return parse(3, depth + 1)
    const token = tokens[at++]
    if (!token) fail('Missing operand')
    const num = Number(token)
    if (Number.isFinite(num)) return () => num
    if (Object.hasOwn(constants, token)) return () => constants[token as keyof typeof constants]
    if (fields.includes(token)) return (r) => r[token] ?? NaN
    if (Object.hasOwn(unary, token) && accept('(')) {
      const operation = unary[token as keyof typeof unary]
      const term = parse(0, depth + 1)
      close()
      return (row) => {
        const value = term(row)
        return Number.isFinite(value) ? operation(value) : NaN
      }
    }
    if (Object.hasOwn(binary, token) && accept('(')) {
      const operation = binary[token as keyof typeof binary]
      const left = parse(0, depth + 1)
      if (!accept(',')) fail('Expected two arguments')
      const right = parse(0, depth + 1)
      close()
      return (row) => {
        const x = left(row),
          y = right(row)
        return Number.isFinite(x) && Number.isFinite(y) ? operation(x, y) : NaN
      }
    }
    return fail('Unknown column or function ' + token)
  }
  function parse(min: number, depth: number): Read {
    let read = primary(depth)
    while (at < tokens.length) {
      const op = tokens[at]
      const level =
        op === '+' || op === '-' ? 1 : op === '*' || op === '/' ? 2 : op === '^' || op === '**' ? 3 : 0
      if (!level || level < min) break
      at++
      const a = read,
        b = parse(level === 3 ? level : level + 1, depth + 1)
      read = (r) => {
        const x = a(r),
          y = b(r)
        if (!Number.isFinite(x) || !Number.isFinite(y)) return NaN
        return op === '+' ? x + y : op === '-' ? x - y : op === '*' ? x * y : op === '/' ? x / y : x ** y
      }
    }
    return read
  }
  const read = parse(0, 0)
  if (at !== tokens.length) fail('Unexpected token ' + tokens[at])
  return (row: Row): number | null => {
    const v = read(row)
    return Number.isFinite(v) ? v : null
  }
}
