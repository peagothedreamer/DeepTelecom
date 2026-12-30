"""Trusted scalar interpreter. The input file is parsed as data and never imported or evaluated."""

import ast
import cmath
import json
import math
import os
import re
import struct
import sys

MAX_SAMPLES = 262144
OPERATORS = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/"}
FUNCTIONS = {
    "abs": abs,
    "conj": lambda z: z.conjugate(),
    "real": lambda z: z.real,
    "imag": lambda z: z.imag,
    "expj": lambda z: cmath.exp(1j * z),
    "phase": cmath.phase,
    "sqrt": cmath.sqrt,
    "tanh": cmath.tanh,
}


def limits(*, memory_mb=128, posix_mb=256):
    if os.name == "nt":
        import ctypes as c
        from ctypes import wintypes as w

        class Basic(c.Structure):
            _fields_ = [
                ("process_time", c.c_longlong),
                ("job_time", c.c_longlong),
                ("flags", w.DWORD),
                ("min_ws", c.c_size_t),
                ("max_ws", c.c_size_t),
                ("active", w.DWORD),
                ("affinity", c.c_size_t),
                ("priority", w.DWORD),
                ("schedule", w.DWORD),
            ]

        class Extended(c.Structure):
            _fields_ = [
                ("basic", Basic),
                ("io", c.c_ulonglong * 6),
                ("process_memory", c.c_size_t),
                ("job_memory", c.c_size_t),
                ("peak_process", c.c_size_t),
                ("peak_job", c.c_size_t),
            ]

        k = c.WinDLL("kernel32", use_last_error=True)
        k.CreateJobObjectW.restype = w.HANDLE
        k.GetCurrentProcess.restype = w.HANDLE
        k.SetInformationJobObject.argtypes = [w.HANDLE, c.c_int, c.c_void_p, w.DWORD]
        k.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
        job = k.CreateJobObjectW(None, None)
        config = Extended()
        config.basic.active = 1
        config.basic.flags = 0x8 | 0x100
        config.process_memory = memory_mb << 20
        if (
            not job
            or not k.SetInformationJobObject(job, 9, c.byref(config), c.sizeof(config))
            or not k.AssignProcessToJobObject(job, k.GetCurrentProcess())
        ):
            raise RuntimeError("process limits unavailable")
    else:
        import resource

        for name, bound in [
            (resource.RLIMIT_AS, posix_mb << 20),
            (resource.RLIMIT_CPU, 6),
            (resource.RLIMIT_FSIZE, 0),
        ]:
            resource.setrlimit(name, (bound, bound))

    def deny(event, args):
        if event in {
            "open",
            "exec",
            "import",
            "os.system",
            "os.fork",
            "os.posix_spawn",
        } or event.startswith(("socket.", "subprocess.", "ctypes.")):
            raise PermissionError("operation outside the numeric interpreter")

    sys.addaudithook(deny)


def parse(source):
    module = ast.parse(source, mode="exec")
    if len(module.body) != 1 or not isinstance(module.body[0], ast.FunctionDef):
        raise ValueError("expected a single function")
    fn = module.body[0]
    a = fn.args
    if (
        not re.fullmatch("[a-z][a-z0-9_]{0,39}", fn.name)
        or fn.returns
        or fn.decorator_list
        or getattr(fn, "type_params", [])
    ):
        raise ValueError("only a plain function is accepted")
    if (
        a.vararg
        or a.kwarg
        or a.kwonlyargs
        or a.posonlyargs
        or not 1 <= len(a.args) <= 9
        or len(a.defaults) != len(a.args) - 1
    ):
        raise ValueError("use x followed by at most eight real parameters with defaults")
    names = [p.arg for p in a.args]
    if (
        names[0] != "x"
        or len(names) != len(set(names))
        or any(
            p.annotation
            or not re.fullmatch("[a-z][a-z0-9_]{0,31}", p.arg)
            or p.arg.startswith("model_")
            for p in a.args
        )
    ):
        raise ValueError("invalid argument")
    defaults = {}
    for name, default in zip(names[1:], a.defaults, strict=True):
        sign = 1
        if isinstance(default, ast.UnaryOp) and isinstance(default.op, ast.USub):
            default = default.operand
            sign = -1
        if (
            not isinstance(default, ast.Constant)
            or type(default.value) not in (int, float)
            or not abs(default.value) <= 1e12
        ):
            raise ValueError("use bounded real parameter defaults")
        defaults[name] = float(default.value) * sign
    if len(fn.body) != 1 or not isinstance(fn.body[0], ast.Return):
        raise ValueError("expected a single return expression")
    program = []

    def emit(t):
        if (
            isinstance(t, ast.Constant)
            and type(t.value) in (int, float, complex)
            and abs(t.value) <= 1e12
        ):
            program.append(("constant", complex(t.value)))
        elif isinstance(t, ast.Name) and t.id in names:
            program.append(("arg", t.id))
        elif isinstance(t, ast.UnaryOp) and isinstance(t.op, ast.USub):
            emit(t.operand)
            program.append(("neg", None))
        elif isinstance(t, ast.BinOp) and type(t.op) in OPERATORS:
            emit(t.left)
            emit(t.right)
            program.append((OPERATORS[type(t.op)], None))
        elif (
            isinstance(t, ast.Call)
            and isinstance(t.func, ast.Name)
            and t.func.id in FUNCTIONS
            and len(t.args) == 1
            and not t.keywords
        ):
            emit(t.args[0])
            program.append(("func", t.func.id))
        else:
            raise ValueError("operation outside the numeric language")

    emit(fn.body[0].value)
    if len(program) > 64:
        raise ValueError("at most 64 scalar instructions per sample")
    return {"id": fn.name, "parameters": defaults, "instructions": len(program)}, program


def transform(raw, program, params):
    out = bytearray(len(raw))
    for i, (real, imag) in enumerate(struct.iter_unpack("<dd", raw)):
        params["x"] = complex(real, imag)
        stack = []
        for op, v in program:
            if op == "arg":
                stack.append(params[v])
            elif op == "constant":
                stack.append(v)
            elif op == "neg":
                stack[-1] = -stack[-1]
            elif op == "func":
                stack[-1] = FUNCTIONS[v](stack[-1])
            else:
                right = stack.pop()
                if op == "+":
                    stack[-1] += right
                elif op == "-":
                    stack[-1] -= right
                elif op == "*":
                    stack[-1] *= right
                else:
                    stack[-1] /= right
        z = stack[0]
        if not math.isfinite(z.real) or not math.isfinite(z.imag):
            raise ValueError("non-finite result")
        struct.pack_into("<dd", out, i * 16, z.real, z.imag)
    return out


def main():
    limits()
    data = json.loads(sys.stdin.buffer.readline(16384))
    info, program = parse(data["source"])
    if data["action"] == "inspect":
        print(json.dumps(info, allow_nan=False))
        return
    raw = sys.stdin.buffer.read(MAX_SAMPLES * 16 + 1)
    if len(raw) > MAX_SAMPLES * 16 or set(data["params"]) != set(info["parameters"]):
        raise ValueError("invalid vector or parameters")
    sys.stdout.buffer.write(transform(raw, program, data["params"]))


if __name__ == "__main__":
    try:
        main()
    except (SyntaxError, ValueError, TypeError, ArithmeticError, KeyError, RecursionError):
        sys.exit(2)
    except (RuntimeError, OSError, MemoryError):
        sys.exit(3)
