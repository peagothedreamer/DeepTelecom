import io
from zipfile import ZipFile

import numpy as np
import pytest
from scipy.io import savemat

from deeptelecom.signal_channel import (
    Waveform,
    artifact_from_cir,
    artifact_from_csi,
    load_metadata_row_waveform,
    load_rfgpt_waveform,
    load_sionna_artifact,
    load_time_varying_csi,
    load_waveform,
    qpsk_waveform,
    read_metadata_csv,
    save_sionna_artifact,
    write_waveform_npz,
)


def test_canonical_iq_and_optional_metadata(tmp_path):
    x = np.arange(8).reshape(2, 4) + 1j
    w = Waveform(x, 1e6, tx_id="base", metadata={"run": np.int64(3)})
    path = write_waveform_npz(tmp_path / "x.npz", w)
    got = load_waveform(path)
    assert got.tx_id == "base" and got.center_frequency_hz is None
    assert got.samples.shape == (2, 4) and got.metadata["run"] == 3
    np.testing.assert_array_equal(got.samples, x)
    with pytest.raises(ValueError, match="stream"):
        got.as_1d()
    with pytest.raises(ValueError, match="conflicting"):
        load_waveform(path, tx_id="different")
    with pytest.raises(FileExistsError):
        write_waveform_npz(path, w)


@pytest.mark.parametrize("compressed", [False, True])
def test_explicit_mat_variables_complex_rows_and_iq(tmp_path, compressed):
    file = tmp_path / "lte.mat"
    x = np.arange(12) + 1j * np.arange(12)[::-1]
    savemat(
        file,
        dict(
            Fs=1e6, y=x[None], y_clean=x[:, None] * 0.9, ival=x.real, qval=x.imag, ignore={"a": "b"}
        ),
        do_compression=compressed,
    )
    with pytest.raises(ValueError, match="ambiguous"):
        load_waveform(file)
    got = load_rfgpt_waveform(file, key="y", tx_id="A", technology="LTE-UL")
    np.testing.assert_array_equal(got.as_1d(), x)
    assert got.metadata["technology"] == "LTE-UL"
    np.testing.assert_array_equal(load_waveform(file, iq_keys=("ival", "qval")).as_1d(), x)
    with pytest.raises(ValueError, match="conflicting"):
        load_waveform(file, key="y", sample_rate_hz=2e6)
    with pytest.raises(ValueError, match="unsupported"):
        load_waveform(file, key="ignore")
    with pytest.raises(KeyError):
        load_waveform(file, key="absent")


def test_explicit_axes_for_small_ambiguous_arrays(tmp_path):
    p = tmp_path / "iq.npy"
    np.save(p, [[1.0, 2.0], [3.0, 4.0]])
    with pytest.raises(ValueError, match="ambiguous"):
        load_waveform(p, sample_rate_hz=1)
    for mode, expected in (("iq_rows", [1 + 3j, 2 + 4j]), ("iq_columns", [1 + 2j, 3 + 4j])):
        np.testing.assert_array_equal(
            load_waveform(p, layout=mode, sample_rate_hz=1).as_1d(), expected
        )
    np.save(p, np.array([[0, 1, 2], [3, 4, 5]], complex))
    assert load_waveform(p, sample_rate_hz=1).samples.shape == (2, 3)
    assert load_waveform(p, layout="streams_first", sample_rate_hz=1).samples.shape == (3, 2)


def test_malformed_iq_and_metadata_root(tmp_path):
    p = tmp_path / "meta.csv"
    sub = tmp_path / "raw"
    sub.mkdir()
    (sub / "a.iq").write_bytes(np.array([0, -1, 32767, -32768], "<i2").tobytes())
    p.write_text("rel_path,technology,Fs\nraw/a.iq,LTE,20000\n")
    row = read_metadata_csv(p)[0]
    got = load_metadata_row_waveform(row, waveform_root=tmp_path, tx_id="b")
    np.testing.assert_array_equal(got.as_1d(), [-1j, 32767 - 32768j])
    (sub / "a.iq").write_bytes(b"oops!")
    with pytest.raises(ValueError, match="complete"):
        load_metadata_row_waveform(row, waveform_root=tmp_path, tx_id="b")
    row["rel_path"] = "../meta.csv"
    with pytest.raises(ValueError, match="root"):
        load_metadata_row_waveform(row, waveform_root=sub, tx_id="b")
    p.write_text("file,file\nfoo,bar\n")
    with pytest.raises(ValueError, match="header"):
        read_metadata_csv(p)


def test_csv_iq_strict(tmp_path):
    p = tmp_path / "a.csv"
    p.write_text("I,Q\n1,-2\n3,4\n")
    np.testing.assert_array_equal(load_waveform(p, sample_rate_hz=1).as_1d(), [1 - 2j, 3 + 4j])
    for body in ("I,Q\n1,2\nbad,3\n", "1,2,3\n", "NaN,2\n", "time,I,Q\n1,2,3\n"):
        p.write_text(body)
        with pytest.raises(ValueError):
            load_waveform(p, sample_rate_hz=1)


def test_new_file_size_and_pickle_checks(tmp_path):
    p = tmp_path / "a.npz"
    np.savez(p, samples=np.ones(12), Fs=1, unused=np.array([None], object))
    with pytest.raises(ValueError, match="object"):
        load_waveform(p)
    header = io.BytesIO()
    np.lib.format.write_array_header_1_0(
        header, dict(shape=(2**35,), descr="<c8", fortran_order=False)
    )
    with ZipFile(p, "w") as z:
        z.writestr("samples.npy", header.getvalue())
    with pytest.raises(ValueError, match="oversized"):
        load_waveform(p, sample_rate_hz=1)
    with ZipFile(p, "w") as z:
        z.writestr("samples.npy", b"")
        with pytest.warns(UserWarning):
            z.writestr("samples.npy", b"")
    with pytest.raises(ValueError, match="duplicate"):
        load_waveform(p, sample_rate_hz=1)
    np.savez(p, samples=np.ones(10), sample_rate_hz=1.0, metadata_json='{"a":1,"a":2}')
    with pytest.raises(ValueError, match="duplicate"):
        load_waveform(p)


@pytest.mark.parametrize(
    "kwargs",
    [
        dict(amplitude=np.nan),
        dict(num_symbols=1.5),
        dict(seed=True),
        dict(num_symbols=2**25),
        dict(center_frequency_hz=np.inf),
        dict(phase_offset_rad=np.nan),
    ],
)
def test_generator_boundaries(kwargs):
    with pytest.raises(ValueError):
        qpsk_waveform(**kwargs)


@pytest.mark.parametrize("x", [np.nan, np.inf, -np.inf, 1e60])
def test_no_unrepresentable_samples(x):
    with pytest.raises(ValueError, match="finite"):
        Waveform([x], 1.0)


def test_timed_csi_and_explicit_selection(tmp_path):
    f = tmp_path / "csi.npz"
    np.savez(f, h=np.array([[1, 2], [3, 4], [5, 6]]), Fs=4)
    link = load_time_varying_csi(f, column=1, snapshot_rate_hz=2)
    np.testing.assert_allclose(link.gain_at(5), [2, 3, 4, 5, 6])
    with pytest.raises(ValueError, match="time support"):
        link.gain_at(6)
    with pytest.raises(ValueError, match="column"):
        load_time_varying_csi(f, column=-1)
    np.savez(f, h=np.ones((2, 3, 4)), Fs=1)
    with pytest.raises(ValueError):
        load_time_varying_csi(f)
    with pytest.raises(IndexError):
        load_sionna_artifact(f, tx_id="b", rx_id="r", rx_index=-1)


def test_official_and_native_port_axes(tmp_path):
    a = np.zeros((2, 2, 3, 2, 3), np.complex64)
    a[1, 1, 2, 1] = [1j, 0.25, 0]
    tau = np.broadcast_to([0.0, 1e-6, -1.0], (2, 3, 3))
    kwargs = dict(
        rx_index=1, tx_index=2, rx_port=1, tx_port=1, tx_id="b", rx_id="r", sample_rate_hz=1e6
    )
    p = tmp_path / "channels.npz"
    np.savez(p, a=a, tau_s=tau, valid=tau >= 0)
    art = load_sionna_artifact(p, **kwargs)
    np.testing.assert_allclose(art.channel().propagate([1]), [1j, 0.25])
    t = np.broadcast_to(tau[:, None, :, None, :], a.shape)
    np.savez(p, a=np.stack((a, 2 * a), axis=-1), tau=t)
    tv = load_sionna_artifact(p, **kwargs)
    np.testing.assert_allclose(tv.path_gains, [[1j, 0.25], [2j, 0.5]])
    with pytest.raises(IndexError):
        load_sionna_artifact(p, **(kwargs | dict(tx_port=2)))
    a[1, 1, 2, 1, -1] = 1
    np.savez(p, a=a, tau_s=tau)
    with pytest.raises(ValueError, match="padding"):
        load_sionna_artifact(p, **kwargs)


@pytest.mark.parametrize("kind", ["flat", "static", "varying"])
def test_normalized_artifact_replay(tmp_path, kind):
    kw = dict(sample_rate_hz=1e6, tx_id="BS", rx_id="RX", metadata={"origin": "numeric"})
    if kind == "flat":
        art = artifact_from_csi([1j, 2j], **kw)
    else:
        values = [1j, 2] if kind == "static" else [[1j, 2], [2j, 3]]
        art = artifact_from_cir(values, [0, 0.25e-6], **kw)
        art.frequencies_hz = np.array([0, 250e3, -250e3])
    p = save_sionna_artifact(tmp_path / "s.npz", art)
    got = load_sionna_artifact(p)
    assert got.tx_id == "BS" and got.rx_id == "RX" and got.metadata == art.metadata
    np.testing.assert_allclose(got.channel().apply([1, 2, 3]), art.channel().apply([1, 2, 3]))
    if kind != "flat":
        np.testing.assert_array_equal(got.cfr, art.cfr)
        with np.load(p, allow_pickle=False) as z:
            broken = {k: z[k] for k in z}
        broken["cfr"] *= 1j
        np.savez(p, **broken)
        with pytest.raises(ValueError, match="stored CFR"):
            load_sionna_artifact(p)


def test_legacy_mat_paths_and_legacy_npz_flat(tmp_path):
    f = tmp_path / "link.mat"
    savemat(f, dict(path_gains=[1j, 2j], tau=[0.0, 0.5e-6], Fs=1e6), do_compression=True)
    a = load_sionna_artifact(f, tx_id="A", rx_id="B")
    np.testing.assert_allclose(a.channel().apply([1]), [2j, 1j])
    p = tmp_path / "legacy.npz"
    np.savez(
        p,
        path_gains=np.array([1, 2, 3]),
        sample_rate_hz=10.0,
        tx_id="a",
        rx_id="b",
        metadata_json="{}",
    )
    b = load_sionna_artifact(p)
    np.testing.assert_allclose(b.channel().apply([1, 1, 1]), [1, 2, 3])


def test_explicit_metadata_key_and_conflicting_clocks(tmp_path):
    savemat(tmp_path / "tx.mat", dict(y=[1j, 2j], y_clean=[2j, 3j], fs=200.0))
    row = dict(file="tx.mat", Fs="200")
    got = load_metadata_row_waveform(row, waveform_root=tmp_path, tx_id="b", key="y_clean")
    np.testing.assert_array_equal(got.as_1d(), [2j, 3j])
    with pytest.raises(ValueError, match="conflicting"):
        load_metadata_row_waveform(
            row | dict(sample_rate="201"), waveform_root=tmp_path, tx_id="b", key="y"
        )
    np.savez(tmp_path / "c.npz", csi=np.ones(5), snapshot_rate_hz=np.nan, Fs=1)
    with pytest.raises(ValueError, match="snapshot_rate_hz"):
        load_sionna_artifact(tmp_path / "c.npz", tx_id="b", rx_id="a")


def test_explicit_mat_key_ignores_unselected_nonnumeric_alias(tmp_path):
    p = tmp_path / "iq.mat"
    savemat(p, dict(samples={"bad": "not selected"}, x=np.arange(8), Fs=10.0))
    got = load_waveform(p, key="x", layout="iq_interleaved")
    np.testing.assert_array_equal(got.as_1d(), [1j, 2 + 3j, 4 + 5j, 6 + 7j])
    with pytest.raises(ValueError, match="nonempty"):
        load_waveform(p, key="")


def test_file_snapshot_clock_and_port_padded_mat(tmp_path):
    p = tmp_path / "one.npz"
    np.savez(p, csi=[1j, 3j], sample_rate_hz=6.0, snapshot_rate_hz=2.0)
    link = load_time_varying_csi(p)
    assert link.snapshot_rate_hz == 2.0
    np.testing.assert_allclose(link.gain_at(4), 1j * np.linspace(1.0, 3.0, 4))
    with pytest.raises(ValueError, match="conflicting"):
        load_time_varying_csi(p, snapshot_rate_hz=3.0)
    mat = tmp_path / "p.mat"
    savemat(
        mat,
        dict(a=[1j, 0.5j, 0j], tau=[0.0, 1.0, -1.0], valid=np.array([True, True, False]), Fs=1.0),
    )
    art = load_sionna_artifact(mat, tx_id="tx", rx_id="rx")
    np.testing.assert_array_equal(art.path_gains, [1j, 0.5j])
