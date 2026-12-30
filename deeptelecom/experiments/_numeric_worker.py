"""Restricted numeric interpreter for project functions. No import or execution of their source."""

import ast
import json
import math
import operator
import re
import sys
from pathlib import Path

# Both locations come from the installed runtime, never the project or the user's module.
if __name__ == "__main__":
    sys.path[:0] = [str(Path(__file__).parent), sys.argv[1]]
    from _algorithm_worker import limits
import numpy as np  # noqa: E402

MAX_ELEMENTS = 1 << 20
MAX_IO = 8 << 20
MAX_STEPS = 200_000

BINARY = {
    ast.Add: np.add,
    ast.Sub: np.subtract,
    ast.Mult: np.multiply,
    ast.Div: np.true_divide,
    ast.FloorDiv: np.floor_divide,
    ast.Pow: np.power,
    ast.Mod: np.remainder,
    ast.MatMult: np.matmul,
    ast.BitXor: np.bitwise_xor,
    ast.BitAnd: np.bitwise_and,
    ast.BitOr: np.bitwise_or,
    ast.LShift: np.left_shift,
    ast.RShift: np.right_shift,
}
COMPARE = {
    ast.Eq: np.equal,
    ast.NotEq: np.not_equal,
    ast.Gt: np.greater,
    ast.Lt: np.less,
    ast.GtE: np.greater_equal,
    ast.LtE: np.less_equal,
}
UNARY = {
    ast.UAdd: np.positive,
    ast.USub: np.negative,
    ast.Invert: np.invert,
    ast.Not: operator.not_,
}
FIXED = {
    "abs": np.abs,
    "len": len,
    "int": int,
    "float": float,
    "complex": complex,
    "round": np.round,
    "min": min,
    "max": max,
    "sum": np.sum,
}
NUMERIC = """abs absolute real imag conj conjugate angle exp expm1 log log1p log2 log10 sqrt square power sign
sin cos tan arcsin arccos arctan arctan2 sinh cosh tanh sinc hypot deg2rad rad2deg
floor ceil round rint mod remainder clip maximum minimum fmax fmin where isfinite
sum mean var std min max ptp median percentile quantile argmin argmax argsort sort
all any count_nonzero unique nonzero flatnonzero diff cumsum cumprod prod unwrap
dot vdot outer cross trace diag diagonal eye triu tril transpose reshape ravel squeeze
array asarray concatenate stack column_stack vstack hstack flip roll repeat tile
zeros ones full zeros_like ones_like full_like linspace logspace arange
hanning hamming blackman bartlett convolve correlate interp searchsorted
logical_and logical_or logical_not logical_xor packbits unpackbits
bincount histogram take take_along_axis broadcast_to moveaxis swapaxes meshgrid
unravel_index ravel_multi_index atleast_1d atleast_2d""".split()
CALLS = {"np." + n: getattr(np, n) for n in NUMERIC}
CALLS.update(
    {
        "np.fft." + n: getattr(np.fft, n)
        for n in "fft ifft fft2 ifft2 fftshift ifftshift fftfreq rfft irfft rfftfreq".split()
    }
)
CALLS.update(
    {
        "np.linalg." + n: getattr(np.linalg, n)
        for n in "lstsq solve pinv norm eigh eigvalsh svd inv det cholesky matrix_rank".split()
    }
)
CALLS.update(FIXED)
KEYWORDS = set(
    (
        "axis axes keepdims ddof initial endpoint num start stop step n s norm d period a_min a_max "
        "left right rcond ord k offset mode weights bins range density minlength return_index "
        "return_inverse return_counts full_matrices compute_uv side decimals indexing repeats"
    ).split()
)
STRINGS = {"left", "right", "same", "valid", "full", "backward", "forward", "ortho", "ij", "xy"}
FIELDS = {"real", "imag", "T", "shape", "ndim", "size"}
ID = re.compile(r"[a-zA-Z][a-zA-Z0-9_]{0,47}")
CONTEXT = {"tick", "time_s", "seed"}
RANDOM = {"normal", "uniform", "integers"}


def call_name(t):
    if isinstance(t, ast.Name):
        return t.id
    if isinstance(t, ast.Attribute):
        return call_name(t.value) + "." + t.attr
    raise ValueError("indirect call forbidden")


def literal(t):
    if (
        isinstance(t, ast.Constant)
        and type(t.value) in (int, float, complex, bool)
        and abs(t.value) <= 1e100
    ):
        if type(t.value) is int and t.value.bit_length() > 63:
            raise ValueError("integer literal too large")
        return t.value
    raise ValueError("numeric constant required")


def describe(source, inputs, outputs):
    mod = ast.parse(source)
    if len(mod.body) != 1 or not isinstance(mod.body[0], ast.FunctionDef):
        raise ValueError("use one plain function")
    fn = mod.body[0]
    a = fn.args
    if (
        not re.fullmatch(r"[a-z][a-z0-9_]{0,39}", fn.name)
        or fn.decorator_list
        or fn.returns
        or getattr(fn, "type_params", [])
    ):
        raise ValueError("invalid numeric function header")
    if a.vararg or a.kwarg or a.kwonlyargs or a.posonlyargs or any(v.annotation for v in a.args):
        raise ValueError("use input names followed by scalar defaults")
    names = [v.arg for v in a.args]
    split = len(names) - len(a.defaults)
    if set(names[:split]) != set(inputs) or len(names) != len(set(names)) or len(a.defaults) > 24:
        raise ValueError("input ports must match the function arguments")
    if any(
        not ID.fullmatch(v) or v in CONTEXT | {"np", "range"} | set(CALLS) | RANDOM for v in names
    ):
        raise ValueError("invalid or reserved name")
    params = {}
    for k, d in zip(names[split:], a.defaults, strict=True):
        v = (
            -literal(d.operand)
            if isinstance(d, ast.UnaryOp) and isinstance(d.op, ast.USub)
            else literal(d)
        )
        if type(v) not in (float, int) or abs(v) > 1e18 or k.startswith("model_"):
            raise ValueError("use finite scalar defaults")
        params[k] = v
    if not isinstance(fn.body[-1], ast.Return):
        raise ValueError("end the function with return")
    value = fn.body[-1].value
    if isinstance(value, ast.Dict):
        if len(value.keys) != len(outputs) or {
            k.value for k in value.keys if isinstance(k, ast.Constant)
        } != set(outputs):
            raise ValueError("return a dict with the exact output port names")
    elif len(outputs) != 1:
        raise ValueError("multiple outputs require a dict of port names")
    allowed = (
        ast.FunctionDef,
        ast.arguments,
        ast.arg,
        ast.Assign,
        ast.AugAssign,
        ast.Return,
        ast.For,
        ast.If,
        ast.Subscript,
        ast.Slice,
        ast.IfExp,
        ast.Name,
        ast.Load,
        ast.Store,
        ast.Tuple,
        ast.List,
        ast.Dict,
        ast.Constant,
        ast.keyword,
        ast.BinOp,
        ast.UnaryOp,
        ast.Compare,
        ast.BoolOp,
        ast.And,
        ast.Or,
        ast.Attribute,
        ast.Call,
        *BINARY,
        *UNARY,
        *COMPARE,
    )
    tree = list(ast.walk(fn))
    if len(tree) > 4096:
        raise ValueError("numeric function exceeds 4096 syntax items")
    for item in tree:
        if not isinstance(item, allowed):
            raise ValueError("operation unavailable: " + type(item).__name__)
        if isinstance(item, ast.FunctionDef) and item is not fn:
            raise ValueError("nested functions unavailable")
        if isinstance(item, ast.Name) and not ID.fullmatch(item.id):
            raise ValueError("invalid name")
        if (
            isinstance(item, ast.Attribute)
            and item.attr not in FIELDS
            and call_name(item) not in {*CALLS, "np.pi", "np.e", "np.fft", "np.linalg"}
        ):
            raise ValueError("attribute unavailable")
        if isinstance(item, ast.Call) and call_name(item.func) not in {*CALLS, *RANDOM, "range"}:
            raise ValueError("function unavailable")
        if isinstance(item, ast.keyword) and item.arg not in KEYWORDS:
            raise ValueError("unsupported keyword")
        if (
            isinstance(item, ast.Return)
            and item is not fn.body[-1]
            or isinstance(item, ast.Dict)
            and item is not value
        ):
            raise ValueError("use one final return")
        if isinstance(item, ast.For) and (
            not isinstance(item.iter, ast.Call)
            or call_name(item.iter.func) != "range"
            or item.orelse
        ):
            raise ValueError("use for ... in range(...)")
    return fn, dict(id=fn.name, parameters=params, instructions=len(tree))


def bounded(value):
    if isinstance(value, (tuple, list)):
        if len(value) > 4096:
            raise ValueError("sequence too long")
        for v in value:
            bounded(v)
    elif value is not None:
        x = np.asarray(value)
        if x.size > MAX_ELEMENTS or x.dtype.kind not in "buifc" or x.ndim > 12:
            raise ValueError("only bounded numeric arrays are permitted")
    return value


class Interpreter:
    def __init__(self, header, inputs):
        self.env = inputs | header["params"] | {k: header[k] for k in CONTEXT}
        self.rng = np.random.default_rng([header["seed"], header["tick"]])
        self.remaining = MAX_STEPS
        self.line = 0

    def expr(self, t):
        self.remaining -= 1
        if self.remaining < 0:
            raise ValueError("instruction budget exceeded")
        if isinstance(t, ast.Name):
            return self.env[t.id]
        if isinstance(t, ast.Constant):
            if t.value is None:
                return None
            return literal(t)
        if isinstance(t, ast.Tuple):
            return tuple(self.expr(v) for v in t.elts)
        if isinstance(t, ast.List):
            return [self.expr(v) for v in t.elts]
        if isinstance(t, ast.Slice):
            return slice(
                *(
                    None if v is None else operator.index(self.expr(v))
                    for v in (t.lower, t.upper, t.step)
                )
            )
        if isinstance(t, ast.Subscript):
            return bounded(self.expr(t.value)[self.expr(t.slice)])
        if isinstance(t, ast.Attribute):
            if t.attr in FIELDS:
                return bounded(getattr(np.asarray(self.expr(t.value)), t.attr))
            if call_name(t) in ("np.e", "np.pi"):
                return math.e if t.attr == "e" else math.pi
        if isinstance(t, ast.BinOp):
            return bounded(BINARY[type(t.op)](self.expr(t.left), self.expr(t.right)))
        if isinstance(t, ast.UnaryOp):
            return bounded(UNARY[type(t.op)](self.expr(t.operand)))
        if isinstance(t, ast.Compare):
            x = self.expr(t.left)
            for i, (op, other) in enumerate(zip(t.ops, t.comparators, strict=True)):
                y = self.expr(other)
                test = COMPARE[type(op)](x, y)
                if i == len(t.ops) - 1 or not test:
                    return bounded(test)
                x = y
        if isinstance(t, ast.BoolOp):
            for term in t.values[:-1]:
                value = self.expr(term)
                if bool(value) == isinstance(t.op, ast.Or):
                    return value
            return self.expr(t.values[-1])
        if isinstance(t, ast.IfExp):
            return self.expr(t.body if self.expr(t.test) else t.orelse)
        if isinstance(t, ast.Call):
            name = call_name(t.func)
            args = [self.expr(v) for v in t.args]
            kwargs = {}
            for k in t.keywords:
                if (
                    isinstance(k.value, ast.Constant)
                    and isinstance(k.value.value, str)
                    and k.value.value in STRINGS
                ):
                    kwargs[k.arg] = k.value.value
                else:
                    kwargs[k.arg] = self.expr(k.value)
            if name in RANDOM:
                if kwargs or len(args) != (3 if name == "integers" else 1):
                    raise ValueError("normal(shape), uniform(shape), integers(low,high,shape)")
                fn = {
                    "normal": self.rng.standard_normal,
                    "uniform": self.rng.random,
                    "integers": self.rng.integers,
                }[name]
            else:
                fn = CALLS[name]
            return bounded(fn(*args, **kwargs))
        raise ValueError("unsupported expression")

    def assign(self, t, value):
        if isinstance(t, ast.Tuple):
            for name, item in zip(t.elts, value, strict=True):
                self.assign(name, item)
        elif isinstance(t, ast.Name) and t.id not in CONTEXT:
            self.env[t.id] = bounded(value)
        elif isinstance(t, ast.Subscript) and isinstance(t.value, ast.Name):
            array = self.env[t.value.id]
            if not isinstance(array, np.ndarray) or not array.flags.writeable:
                raise ValueError("create a new numeric array before indexed assignment")
            array[self.expr(t.slice)] = value
        else:
            raise ValueError("invalid assignment")

    def block(self, body):
        for stmt in body:
            self.line = stmt.lineno
            if isinstance(stmt, ast.Assign):
                value = self.expr(stmt.value)
                for t in stmt.targets:
                    self.assign(t, value)
            elif isinstance(stmt, ast.AugAssign):
                self.assign(
                    stmt.target,
                    BINARY[type(stmt.op)](self.expr(stmt.target), self.expr(stmt.value)),
                )
            elif isinstance(stmt, ast.If):
                self.block(stmt.body if self.expr(stmt.test) else stmt.orelse)
            elif isinstance(stmt, ast.For):
                seq = range(*(operator.index(self.expr(v)) for v in stmt.iter.args))
                if len(seq) > 8192 or stmt.iter.keywords:
                    raise ValueError("loop exceeds 8192 iterations")
                for i in seq:
                    self.assign(stmt.target, i)
                    self.block(stmt.body)
            else:
                raise ValueError("unsupported statement")

    def run(self, fn, outputs):
        self.block(fn.body[:-1])
        self.line = fn.body[-1].lineno
        value = fn.body[-1].value
        if isinstance(value, ast.Dict):
            return {k.value: self.expr(v) for k, v in zip(value.keys, value.values, strict=True)}
        return {next(iter(outputs)): self.expr(value)}


def numeric(data, meta):
    x = np.asarray(data)
    dtype = np.dtype(meta["dtype"])
    if x.shape != tuple(meta["shape"]):
        raise ValueError("output does not match declared tensor shape")
    if x.dtype.kind not in "buifc" or x.size > MAX_ELEMENTS or not np.isfinite(x).all():
        raise ValueError("output must be finite numeric data")
    if x.dtype.kind == "c" and dtype.kind != "c":
        raise ValueError("choose a complex output or explicitly take the real part")
    if dtype.kind in "iub":
        if dtype.kind == "b":
            if np.any((x != 0) & (x != 1)):
                raise ValueError("invalid boolean")
        else:
            bounds = np.iinfo(dtype)
            if np.any(x < bounds.min) or np.any(x > bounds.max) or np.any(x != np.floor(x)):
                raise ValueError("invalid integer output")
    result = x.astype(dtype)
    if not np.isfinite(result).all() or (dtype.kind in "iub" and not np.array_equal(x, result)):
        raise ValueError("output cannot be represented without overflow")
    return result.tobytes()


def main():
    # Load only trusted numerical code before denying imports, files and network calls.
    rng = np.random.default_rng(0)
    np.percentile(rng.standard_normal((2, 2)), 50, axis=0)
    np.histogram(np.arange(3), bins=2)
    np.linalg.lstsq(np.eye(2), np.ones(2), rcond=None)
    np.fft.fft2(np.eye(2))
    np.seterr(over="raise", invalid="raise", divide="raise", under="ignore")
    limits(memory_mb=384, posix_mb=1024)
    header = json.loads(sys.stdin.buffer.readline(131072))
    fn, info = describe(header["source"], header["inputs"], header["outputs"])
    if "params" not in header:
        print(json.dumps(info, allow_nan=False))
        return
    if set(header["params"]) != set(info["parameters"]):
        raise ValueError("parameter mismatch")
    raw = sys.stdin.buffer.read(MAX_IO + 1)
    offset = 0
    inputs = {}
    for key, meta in header["inputs"].items():
        size = math.prod(meta["shape"])
        x = np.frombuffer(raw, dtype=meta["dtype"], count=size, offset=offset)
        offset += x.nbytes
        inputs[key] = x.reshape(meta["shape"])
    if offset != len(raw) or offset > MAX_IO:
        raise ValueError("invalid input length")
    interpreter = Interpreter(header, inputs)
    try:
        values = interpreter.run(fn, header["outputs"])
        out = b"".join(numeric(values[k], v) for k, v in header["outputs"].items())
    except (
        ArithmeticError,
        TypeError,
        ValueError,
        AttributeError,
        KeyError,
        IndexError,
        RecursionError,
    ) as exc:
        print(json.dumps(dict(line=interpreter.line, reason=type(exc).__name__)), file=sys.stderr)
        sys.exit(2)
    if len(out) > MAX_IO:
        raise ValueError("output too large")
    sys.stdout.buffer.write(out)


if __name__ == "__main__":
    try:
        main()
    except (
        SyntaxError,
        ValueError,
        TypeError,
        ArithmeticError,
        KeyError,
        AttributeError,
        RecursionError,
    ):
        sys.exit(2)
    except (RuntimeError, MemoryError, OSError):
        sys.exit(3)
