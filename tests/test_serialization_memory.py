"""Regression tests for serialization memory and compatibility.

The serialization path used to route data through temporary
``std::stringstream`` objects, so a ``tobytes``/``frombytes`` round trip
briefly held several copies of the whole trie, and ``StringTrie`` built
intermediate blobs and slices while composing/reading its payload.  These
tests pin the observable contract: bytes are unchanged, payload/keys map the
same way, corrupt input fails the same way, and the Python-level allocation
overhead stays bounded.
"""

import gc
import pickle
import tracemalloc

import pytest

import marisa_trie


def _trace_extra_peak(func, result_size):
    """Return ``peak - result_size`` for allocations made while calling func."""
    gc.collect()
    tracemalloc.start()
    try:
        tracemalloc.reset_peak()
        func()
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return peak - result_size


def _build_many(prefix="key", count=20_000):
    return [f"{prefix}{i:06d}" for i in range(count)]


def test_trie_tobytes_has_no_extra_copy():
    keys = _build_many()
    trie = marisa_trie.Trie(keys)
    size = len(trie.tobytes())
    # Serializing into the destination object allocates essentially nothing
    # beyond the returned bytes.
    extra = _trace_extra_peak(trie.tobytes, size)
    assert extra <= 0.25 * size


def test_trie_frombytes_does_not_copy_input():
    keys = _build_many()
    blob = marisa_trie.Trie(keys).tobytes()
    extra = _trace_extra_peak(
        lambda: marisa_trie.Trie().frombytes(blob), len(blob)
    )
    # Reading the trie reallocates its internal vectors but must not allocate
    # a second copy of the input blob.  Tracemalloc only counts Python
    # allocations, so the bound is on top of the native trie rebuild.
    assert extra <= 0.5 * len(blob)


def test_stringtrie_payload_roundtrip_preserves_mapping():
    data = [(f"k{i:05d}", f"v{i % 97}") for i in range(20_000)]
    trie = marisa_trie.StringTrie(data)
    blob = trie.tobytes()

    extra = _trace_extra_peak(lambda: trie.tobytes(), len(blob))
    assert extra <= 0.25 * len(blob)

    restored = marisa_trie.StringTrie().frombytes(blob)
    assert restored == trie
    assert dict(restored.items()) == dict(data)
    # Reading back must not allocate a second copy of the input.
    extra = _trace_extra_peak(
        lambda: marisa_trie.StringTrie().frombytes(blob), len(blob)
    )
    assert extra <= 0.5 * len(blob)


def test_stringtrie_tobytes_is_stable():
    data = [(f"k{i:05d}", f"v{i % 13}") for i in range(5_000)]
    trie = marisa_trie.StringTrie(data)
    first = trie.tobytes()
    assert first == trie.tobytes()
    assert trie.frombytes(first) is trie
    assert first == trie.tobytes()


@pytest.mark.parametrize(
    "blob_transform",
    [
        lambda b: b[:-4],                      # truncated payload
        lambda b: b"not-a-trie" * 8,           # wrong magic / junk
        lambda b: b"\x00" * len(b),            # same-length zeros
    ],
)
def test_stringtrie_rejects_corrupt_payload(blob_transform):
    trie = marisa_trie.StringTrie([("foo", "x"), ("bar", "y")])
    blob = trie.tobytes()
    corrupt = blob_transform(blob)
    with pytest.raises(ValueError):
        marisa_trie.StringTrie().frombytes(corrupt)


def test_stringtrie_out_of_range_value_id_rejected():
    # Patch the id map inside a valid blob so one value id points past the
    # value trie; loading must still reject it the same way as before.
    import struct

    header = struct.Struct("<8sHHIII")
    trie = marisa_trie.StringTrie([("foo", "x"), ("bar", "y")])
    blob = bytearray(trie.tobytes())
    _, _, _, key_len, value_len, _ = header.unpack(blob[: header.size])
    id_map_start = header.size + key_len + value_len

    # A value id just past the end of the (2-entry) value trie.
    struct.pack_into("<I", blob, id_map_start, 2)
    with pytest.raises(ValueError):
        marisa_trie.StringTrie().frombytes(bytes(blob))

    # Values that overflow the signed int used for ids keep the historic
    # behavior (OverflowError), which callers already rely on.
    struct.pack_into("<I", blob, id_map_start, 0xFFFFFFFF)
    with pytest.raises(OverflowError):
        marisa_trie.StringTrie().frombytes(bytes(blob))


def test_trie_corrupt_input_raises_runtime_error():
    keys = ["foo", "bar", "foobar"]
    trie = marisa_trie.Trie(keys)
    blob = trie.tobytes()
    with pytest.raises(RuntimeError):
        marisa_trie.Trie().frombytes(blob[:10])
    with pytest.raises(RuntimeError):
        marisa_trie.Trie().frombytes(b"x" * len(blob))


def test_bytes_trie_payload_roundtrip_bytes_identical():
    data = [("foo", b"first"), ("foo", b"second"), ("bar", b"\x00\xff"), ("", b"")]
    trie = marisa_trie.BytesTrie(data)
    blob = trie.tobytes()
    restored = marisa_trie.BytesTrie().frombytes(blob)
    assert restored.tobytes() == blob
    assert sorted(restored["foo"]) == sorted(trie["foo"])
    assert dict(restored.items()) == dict(trie.items())


def test_pickle_roundtrip_all_types():
    cases = [
        marisa_trie.Trie(["foo", "bar"]),
        marisa_trie.BinaryTrie([b"foo", b"bar"]),
        marisa_trie.BytesTrie([("foo", b"x"), ("foo", b"y")]),
        marisa_trie.RecordTrie("<HH", [("foo", (1, 2))]),
        marisa_trie.StringTrie([("foo", "x"), ("bar", "y")]),
    ]
    for trie in cases:
        restored = pickle.loads(pickle.dumps(trie))
        assert restored == trie
