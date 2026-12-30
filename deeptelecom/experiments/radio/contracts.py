"""Shared dimensions for RF nodes. All complex samples use a baseband convention."""

from dataclasses import replace

from ..contracts import Port, Spec

BITS = Port("Bits", "1", ("bit",))
SYMBOLS = Port("Symbols", "1", ("symbol",))
GRID = Port("ResourceGrid", "1", ("ofdm_symbol", "subcarrier"))
BLOCKS = Port("Waveform", "1", ("ofdm_symbol", "sample"))
IQ = Port("Waveform", "1", ("sample",))
METRICS = Port("Metrics", "1", ("metric",))


def spec(port, shape, dtype="complex128", *, source=None, **kwargs):
    """Keep physical clocks when changing representation. Metadata is explicitly selected."""
    if source is not None:
        kwargs = (
            dict(
                fs=source.fs,
                fc=source.fc,
                t0=source.t0,
                frame=source.frame,
                time_reference=source.time_reference,
            )
            | kwargs
        )
    return Spec(port.kind, port.unit, port.axes, shape, dtype, role=port.role, **kwargs)


def metrics(*columns):
    names, units = zip(*columns, strict=True)
    return spec(
        METRICS,
        (len(columns),),
        "float64",
        attrs={"names": list(names), "units": list(units)},
    )


def compare_axes(a, b, *, check_shape=True):
    for key in ("capture_start_s", "replay_scale", "replay_delay_reference"):
        if key in a.attrs and key in b.attrs and a.attrs[key] != b.attrs[key]:
            raise ValueError(f"Mismatched {key}. Align recordings before comparison.")
    if check_shape and (a.shape != b.shape or a.axes != b.axes):
        raise ValueError(f"Different tensor axes or shapes: {a.axes} {a.shape}, {b.axes} {b.shape}")
    if a.frame != b.frame or a.t0 != b.t0 or a.time_reference != b.time_reference:
        raise ValueError("Mismatched frame or time origin. Align the measurements explicitly.")
    for key in ("fs", "fc"):
        v, w = getattr(a, key), getattr(b, key)
        if v is not None and w is not None and v != w:
            raise ValueError(f"Mismatched {key}. Resample or convert carrier explicitly.")


def reference(port):
    return replace(port, role="reference")
