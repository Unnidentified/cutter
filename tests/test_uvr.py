from __future__ import annotations

import io
from contextlib import redirect_stderr

import pytest

pytest.importorskip("tqdm")

from cutter import uvr  # noqa: E402


@pytest.fixture
def hooked():
    import tqdm

    original = tqdm.tqdm
    uvr._hooked = False
    uvr._ensure_tqdm_hook()
    yield tqdm.tqdm
    tqdm.tqdm = original
    uvr._hooked = False
    uvr._callback = None


def test_iterator_bars_are_forwarded_and_silent(hooked):
    seen = []
    uvr._callback = lambda n, total, unit: seen.append((n, total, unit))
    err = io.StringIO()
    with redirect_stderr(err):
        assert list(hooked(range(4))) == [0, 1, 2, 3]
    assert seen[-1][0] == 4 and seen[-1][1] == 4
    assert [n for n, *_ in seen] == sorted(n for n, *_ in seen)
    assert err.getvalue() == ""  # nothing drawn on the terminal


def test_manual_update_bars_report_unit(hooked):
    seen = []
    uvr._callback = lambda n, total, unit: seen.append((n, total, unit))
    bar = hooked(total=100, unit="iB", unit_scale=True)
    bar.update(40)
    bar.close()
    assert (40, 100, "iB") in seen


def test_hook_is_installed_once(hooked):
    import tqdm

    first = tqdm.tqdm
    uvr._ensure_tqdm_hook()
    assert tqdm.tqdm is first
