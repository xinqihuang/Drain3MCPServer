"""Structured output models returned by the MCP tools."""

from typing import Literal

from pydantic import BaseModel, Field


class Parameter(BaseModel):
    """A dynamic value extracted from a log template."""

    value: str
    mask_name: str


class TemplateRecord(BaseModel):
    """A learned Drain3 cluster."""

    cluster_id: int
    cluster_size: int
    template: str


class ParseResult(BaseModel):
    """Result for one training or inference operation."""

    log_message: str
    matched: bool
    cluster_id: int | None = None
    cluster_size: int | None = None
    template: str | None = None
    change_type: str = "none"
    parameters: list[Parameter] = Field(default_factory=list)


class BatchResult(BaseModel):
    """Results and summary counters for a batch of logs."""

    mode: Literal["train", "match"]
    total: int
    matched: int
    unmatched: int
    changed: int
    results: list[ParseResult]


class TemplateList(BaseModel):
    """Paginated template list."""

    total: int
    offset: int
    limit: int
    templates: list[TemplateRecord]


class ServerStats(BaseModel):
    """Current miner configuration and aggregate state."""

    engine: str
    cluster_count: int
    total_messages: int
    persistence_enabled: bool
    state_path: str | None
    similarity_threshold: float
    depth: int
    max_children: int
    max_clusters: int | None


class ParameterExtractionResult(BaseModel):
    """Parameters extracted using a caller-supplied template."""

    matched: bool
    template: str
    log_message: str
    parameters: list[Parameter] = Field(default_factory=list)


class SaveResult(BaseModel):
    """Result of an explicit state snapshot."""

    saved: bool
    state_path: str | None
    cluster_count: int
    total_messages: int

