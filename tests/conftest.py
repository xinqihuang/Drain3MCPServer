from pathlib import Path

import pytest

from drain3_mcp_server.service import Drain3Service
from drain3_mcp_server.settings import Settings


@pytest.fixture
def service(tmp_path: Path) -> Drain3Service:
    return Drain3Service(Settings(state_path=tmp_path / "state.bin"))

