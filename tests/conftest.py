from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from .service import StandInService, standing_in


@pytest.fixture
def service() -> Iterator[StandInService]:
    with standing_in() as service:
        yield service


@pytest.fixture
def documents(tmp_path: Path) -> tuple[Path, Path]:
    original = tmp_path / "lease v1.docx"
    modified = tmp_path / "lease v2.pdf"
    original.write_bytes(b"The buyer pays the price in May.")
    modified.write_bytes(b"The buyer pays the price in June.")
    return original, modified
