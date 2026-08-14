"""Environment-based server configuration."""

import os
from contextlib import AbstractContextManager
from dataclasses import dataclass
from importlib.resources import as_file, files
from pathlib import Path


def _optional_path(value: str | None, default: Path) -> Path | None:
    if value is None:
        return default
    if value.strip().lower() in {"", "none", ":memory:"}:
        return None
    return Path(value).expanduser()


@dataclass(frozen=True, slots=True)
class Settings:
    """Runtime settings. All paths are resolved when the service is created."""

    config_path: Path | None = None
    state_path: Path | None = Path("data/drain3_state.bin")
    max_batch_size: int = 1_000

    @classmethod
    def from_env(cls) -> "Settings":
        raw_batch_size = os.getenv("DRAIN3_MCP_MAX_BATCH_SIZE", "1000")
        try:
            max_batch_size = int(raw_batch_size)
        except ValueError as exc:
            raise ValueError("DRAIN3_MCP_MAX_BATCH_SIZE must be an integer") from exc
        if max_batch_size < 1:
            raise ValueError("DRAIN3_MCP_MAX_BATCH_SIZE must be at least 1")

        config_value = os.getenv("DRAIN3_MCP_CONFIG_PATH")
        config_path = Path(config_value).expanduser() if config_value else None
        state_path = _optional_path(
            os.getenv("DRAIN3_MCP_STATE_PATH"), Path("data/drain3_state.bin")
        )
        return cls(
            config_path=config_path,
            state_path=state_path,
            max_batch_size=max_batch_size,
        )

    def config_file(self) -> AbstractContextManager[Path]:
        """Return a context manager yielding the custom or packaged INI file."""
        if self.config_path is not None:
            from contextlib import nullcontext

            return nullcontext(self.config_path.expanduser().resolve())
        return as_file(files("drain3_mcp_server").joinpath("default_drain3.ini"))
