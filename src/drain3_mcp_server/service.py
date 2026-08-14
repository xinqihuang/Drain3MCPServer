"""Thread-safe application service around Drain3."""

from pathlib import Path
from threading import RLock
from typing import Literal

from drain3.template_miner import TemplateMiner
from drain3.template_miner_config import TemplateMinerConfig

from drain3_mcp_server.models import (
    BatchResult,
    Parameter,
    ParameterExtractionResult,
    ParseResult,
    SaveResult,
    ServerStats,
    TemplateList,
    TemplateRecord,
)
from drain3_mcp_server.persistence import AtomicFilePersistence
from drain3_mcp_server.settings import Settings

FullSearchStrategy = Literal["never", "fallback", "always"]
SortBy = Literal["cluster_id", "cluster_size", "template"]


class Drain3Service:
    """Own one Drain3 miner and serialize access to its mutable state."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or Settings.from_env()
        self._lock = RLock()

        with self.settings.config_file() as config_path:
            resolved_config_path = Path(config_path)
            if not resolved_config_path.is_file():
                raise FileNotFoundError(f"Drain3 config file not found: {resolved_config_path}")
            config = TemplateMinerConfig()
            config.load(str(resolved_config_path))

        # Drain3 0.9.11 reads this INI value with ConfigParser.get instead of
        # getint. Normalize it here so parameter extraction works with the
        # latest published Drain3 package as well as its newer source branch.
        config.parameter_extraction_cache_capacity = int(
            config.parameter_extraction_cache_capacity
        )

        self._state_path = (
            self.settings.state_path.expanduser().resolve()
            if self.settings.state_path is not None
            else None
        )
        persistence = (
            AtomicFilePersistence(self._state_path) if self._state_path is not None else None
        )
        self.miner = TemplateMiner(persistence_handler=persistence, config=config)

    @staticmethod
    def _validate_log_message(log_message: str) -> None:
        if not isinstance(log_message, str) or not log_message.strip():
            raise ValueError("log_message must be a non-empty string")

    def _parameters(self, template: str, log_message: str) -> list[Parameter]:
        extracted = self.miner.extract_parameters(template, log_message, exact_matching=True)
        if extracted is None:
            return []
        return [Parameter(value=item.value, mask_name=item.mask_name) for item in extracted]

    def train(self, log_message: str, extract_parameters: bool = True) -> ParseResult:
        """Train on one log line and return its learned cluster."""
        self._validate_log_message(log_message)
        with self._lock:
            result = self.miner.add_log_message(log_message)
            template = str(result["template_mined"])
            parameters = self._parameters(template, log_message) if extract_parameters else []
            return ParseResult(
                log_message=log_message,
                matched=True,
                cluster_id=int(result["cluster_id"]),
                cluster_size=int(result["cluster_size"]),
                template=template,
                change_type=str(result["change_type"]),
                parameters=parameters,
            )

    def match(
        self,
        log_message: str,
        full_search_strategy: FullSearchStrategy = "fallback",
        extract_parameters: bool = True,
    ) -> ParseResult:
        """Match one log line without changing the learned model."""
        self._validate_log_message(log_message)
        if full_search_strategy not in {"never", "fallback", "always"}:
            raise ValueError("full_search_strategy must be never, fallback, or always")
        with self._lock:
            cluster = self.miner.match(log_message, full_search_strategy)
            if cluster is None:
                return ParseResult(log_message=log_message, matched=False)
            template = cluster.get_template()
            parameters = self._parameters(template, log_message) if extract_parameters else []
            return ParseResult(
                log_message=log_message,
                matched=True,
                cluster_id=cluster.cluster_id,
                cluster_size=cluster.size,
                template=template,
                parameters=parameters,
            )

    def process_many(
        self,
        log_messages: list[str],
        mode: Literal["train", "match"],
        full_search_strategy: FullSearchStrategy = "fallback",
        extract_parameters: bool = True,
    ) -> BatchResult:
        """Train or match a bounded list of log lines."""
        if not log_messages:
            raise ValueError("log_messages must contain at least one item")
        if len(log_messages) > self.settings.max_batch_size:
            raise ValueError(
                f"batch contains {len(log_messages)} items; maximum is "
                f"{self.settings.max_batch_size}"
            )

        with self._lock:
            if mode == "train":
                results = [self.train(message, extract_parameters) for message in log_messages]
            elif mode == "match":
                results = [
                    self.match(message, full_search_strategy, extract_parameters)
                    for message in log_messages
                ]
            else:  # pragma: no cover - protected by the Literal annotation at the MCP boundary
                raise ValueError("mode must be train or match")

        matched = sum(result.matched for result in results)
        changed = sum(result.change_type != "none" for result in results)
        return BatchResult(
            mode=mode,
            total=len(results),
            matched=matched,
            unmatched=len(results) - matched,
            changed=changed,
            results=results,
        )

    def list_templates(
        self,
        sort_by: SortBy = "cluster_id",
        descending: bool = False,
        limit: int = 100,
        offset: int = 0,
    ) -> TemplateList:
        """Return a sorted, paginated view of learned templates."""
        if sort_by not in {"cluster_id", "cluster_size", "template"}:
            raise ValueError("sort_by must be cluster_id, cluster_size, or template")
        if not 1 <= limit <= 1_000:
            raise ValueError("limit must be between 1 and 1000")
        if offset < 0:
            raise ValueError("offset must be zero or greater")

        with self._lock:
            records = [
                TemplateRecord(
                    cluster_id=cluster.cluster_id,
                    cluster_size=cluster.size,
                    template=cluster.get_template(),
                )
                for cluster in self.miner.drain.clusters
            ]
        records.sort(key=lambda record: getattr(record, sort_by), reverse=descending)
        return TemplateList(
            total=len(records),
            offset=offset,
            limit=limit,
            templates=records[offset : offset + limit],
        )

    def extract_parameters(
        self, log_template: str, log_message: str, exact_matching: bool = True
    ) -> ParameterExtractionResult:
        """Extract dynamic parameters according to a Drain3 template."""
        self._validate_log_message(log_template)
        self._validate_log_message(log_message)
        with self._lock:
            extracted = self.miner.extract_parameters(
                log_template, log_message, exact_matching=exact_matching
            )
        parameters = (
            []
            if extracted is None
            else [Parameter(value=item.value, mask_name=item.mask_name) for item in extracted]
        )
        return ParameterExtractionResult(
            matched=extracted is not None,
            template=log_template,
            log_message=log_message,
            parameters=parameters,
        )

    def stats(self) -> ServerStats:
        """Return model size and effective Drain3 settings."""
        with self._lock:
            config = self.miner.config
            clusters = list(self.miner.drain.clusters)
            return ServerStats(
                engine=type(self.miner.drain).__name__,
                cluster_count=len(clusters),
                total_messages=sum(cluster.size for cluster in clusters),
                persistence_enabled=self.miner.persistence_handler is not None,
                state_path=str(self._state_path) if self._state_path is not None else None,
                similarity_threshold=config.drain_sim_th,
                depth=config.drain_depth,
                max_children=config.drain_max_children,
                max_clusters=config.drain_max_clusters,
            )

    def save(self) -> SaveResult:
        """Explicitly persist the current model, including up-to-date counters."""
        with self._lock:
            if self.miner.persistence_handler is not None:
                self.miner.save_state("explicit MCP save")
                saved = True
            else:
                saved = False
            stats = self.stats()
        return SaveResult(
            saved=saved,
            state_path=stats.state_path,
            cluster_count=stats.cluster_count,
            total_messages=stats.total_messages,
        )
