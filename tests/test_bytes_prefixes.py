"""Regression tests for the linear-time ``BytesTrie.prefixes`` path.

The old implementation re-ran a full predictive search for every prefix
length, which made prefix enumeration quadratic in the query length.  The
replacement performs a single pass over the encoded key; these tests pin
the returned keys and their ascending-length order against a brute-force
oracle (with the default separator, which never occurs in UTF-8 keys).
"""
import os
import random
import struct

import pytest

import marisa_trie


def test_chain_prefixes_order_and_iterator():
    trie = marisa_trie.BytesTrie(
        [("fo", b"y"), ("foo", b"a"), ("foobar", b"x")]
    )
    assert trie.prefixes("foobar") == ["fo", "foo", "foobar"]
    assert trie.prefixes("foo") == ["fo", "foo"]
    assert trie.prefixes("bar") == []
    assert trie.prefixes("b") == []
    assert list(trie.iter_prefixes("foobar")) == ["fo", "foo", "foobar"]
    # Repeated payloads for the same key do not change prefix keys.
    trie2 = marisa_trie.BytesTrie(
        [("foo", b"a"), ("foo", b"b"), ("fo", b"y")]
    )
    assert trie2.prefixes("foobar") == ["fo", "foo"]


def test_empty_query_returns_empty_list():
    trie = marisa_trie.BytesTrie([("", b"empty-key"), ("a", b"x")])
    assert trie.prefixes("") == []
    assert list(trie.iter_prefixes("")) == []


def _oracle_prefixes(keys, query):
    key_set = set(keys)
    return [query[:i] for i in range(1, len(query) + 1) if query[:i] in key_set]


@pytest.mark.parametrize("num_tries", [1, 2, 3, 7])
@pytest.mark.parametrize("binary", [False, True])
def test_random_long_keys_match_oracle(num_tries, binary):
    rng = random.Random(596)
    alphabet = "abcdefghijklmnopqrstuvwxyz"
    keys = set()
    pairs = []
    # A chain of every prefix of a long stem guarantees many hits.
    stem = "a" * 256
    for i in range(1, 257):
        key = stem[:i]
        keys.add(key)
        pairs.append((key, struct.pack("<H", i & 0xFFFF)))
    # Random long keys and a few short ones.
    for _ in range(300):
        length = rng.randint(1, 220)
        key = "".join(rng.choice(alphabet) for _ in range(length))
        keys.add(key)
        pairs.append((key, bytes(rng.randrange(256) for _ in range(rng.randint(0, 8)))))

    trie = marisa_trie.BytesTrie(
        pairs, num_tries=num_tries, binary=binary,
        cache_size=marisa_trie.NORMAL_CACHE, order=marisa_trie.WEIGHT_ORDER,
    )

    queries = [stem, stem[:128], stem[:1]]
    for _ in range(120):
        queries.append("".join(rng.choice(alphabet) for _ in range(rng.randint(1, 300))))
    # Include prefixes of built keys as queries.
    for key in list(keys)[:40]:
        queries.extend(key[:i] for i in range(1, min(len(key), 120) + 1) if rng.random() < 0.5)

    for query in queries:
        expected = _oracle_prefixes(keys, query)
        assert trie.prefixes(query) == expected
        assert list(trie.iter_prefixes(query)) == expected


def test_unicode_and_emoji_long_chain():
    for char, width in [("字", 3), ("😀", 4), ("é", 2)]:
        length = 60
        pairs = [(char * i, str(i).encode()) for i in range(1, length + 1)]
        trie = marisa_trie.BytesTrie(pairs)
        query = char * length
        assert trie.prefixes(query) == [char * i for i in range(1, length + 1)]
        assert list(trie.iter_prefixes(query)) == [
            char * i for i in range(1, length + 1)
        ]
        # A query extending past the chain still reports the chain.
        assert trie.prefixes(char * (length + 5)) == [
            char * i for i in range(1, length + 1)
        ]


def test_custom_noncolliding_separator():
    trie = marisa_trie.BytesTrie(
        [("foo", b"bar"), ("fo", b"baz"), ("f", b"qux")],
        value_separator=b"|",
    )
    assert trie.prefixes("foobar") == ["f", "fo", "foo"]


def test_prefixes_after_save_load_and_mmap(tmp_path):
    stem = "p" * 200
    pairs = [(stem[:i], b"x") for i in range(1, 201)]
    trie = marisa_trie.BytesTrie(pairs)
    path = str(tmp_path / "prefixes.marisa")
    trie.save(path)

    loaded = marisa_trie.BytesTrie()
    loaded.load(path)
    mmapped = marisa_trie.BytesTrie()
    mmapped.mmap(path)

    expected = [stem[:i] for i in range(1, 201)]
    assert loaded.prefixes(stem) == expected
    assert mmapped.prefixes(stem) == expected
    assert mmapped.prefixes(stem + "missing") == expected


def test_record_trie_prefixes():
    trie = marisa_trie.RecordTrie("<H", [("r" * i, (i,)) for i in range(1, 64)])
    assert trie.prefixes("r" * 63) == ["r" * i for i in range(1, 64)]
    assert list(trie.iter_prefixes("r" * 10)) == ["r" * i for i in range(1, 11)]
    assert trie["r" * 42] == [(42,)]
