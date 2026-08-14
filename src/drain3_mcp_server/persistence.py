"""Persistence adapters used by the Drain3 service."""

import os
from pathlib import Path

from drain3.persistence_handler import PersistenceHandler


class AtomicFilePersistence(PersistenceHandler):
    """Persist snapshots with an atomic replace to avoid partial state files."""

    def __init__(self, file_path: Path) -> None:
        self.file_path = file_path.expanduser().resolve()
        self.file_path.parent.mkdir(parents=True, exist_ok=True)

    def save_state(self, state: bytes) -> None:
        temporary_path = self.file_path.with_name(f".{self.file_path.name}.tmp")
        temporary_path.write_bytes(state)
        os.replace(temporary_path, self.file_path)

    def load_state(self) -> bytes | None:
        if not self.file_path.is_file():
            return None
        return self.file_path.read_bytes()

