"""Shared field comparison for immutable local and in-tab experiment inputs."""


def differences(before, after):
    """Record field paths, not copies of large scene geometry or embedded observations."""
    changed = []
    fixed = []

    def visit(a, b, path):
        if a == b and type(a) is type(b):
            fixed.append(path)
        elif isinstance(a, dict) and isinstance(b, dict):
            for k in sorted(a.keys() | b.keys()):
                child = f"{path}.{k}" if path else k
                if k in a and k in b:
                    visit(a[k], b[k], child)
                else:
                    changed.append(child)
        elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b) <= 256:
            for i, (x, y) in enumerate(zip(a, b, strict=True)):
                visit(x, y, f"{path}[{i}]")
        else:
            changed.append(path)

    visit(before, after, "")
    return changed, fixed
