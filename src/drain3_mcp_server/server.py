"""MCP protocol adapter and command-line entrypoint."""

import argparse
import json
from typing import Literal

from mcp.server import MCPServer
from mcp.types import ToolAnnotations

from drain3_mcp_server.models import (
    BatchResult,
    ParameterExtractionResult,
    ParseResult,
    SaveResult,
    ServerStats,
    TemplateList,
)
from drain3_mcp_server.service import Drain3Service, FullSearchStrategy, SortBy


def create_server(service: Drain3Service | None = None) -> MCPServer:
    """Build an MCP server around a service instance."""
    drain_service = service or Drain3Service()
    server = MCPServer(
        "Drain3 Log Template Miner",
        instructions=(
            "Use train_log/train_logs to teach Drain3 from representative logs. "
            "Use match_log/match_logs for read-only inference against learned templates. "
            "Call save_state after training when durable message counters are important."
        ),
    )

    mutating = ToolAnnotations(
        readOnlyHint=False,
        destructiveHint=False,
        idempotentHint=False,
        openWorldHint=False,
    )
    read_only = ToolAnnotations(
        readOnlyHint=True,
        destructiveHint=False,
        idempotentHint=True,
        openWorldHint=False,
    )

    @server.tool(annotations=mutating)
    def train_log(log_message: str, extract_parameters: bool = True) -> ParseResult:
        """Train Drain3 with one log line and return its cluster and extracted parameters."""
        return drain_service.train(log_message, extract_parameters)

    @server.tool(annotations=mutating)
    def train_logs(
        log_messages: list[str], extract_parameters: bool = True
    ) -> BatchResult:
        """Train Drain3 with a batch of log lines in the provided order."""
        return drain_service.process_many(
            log_messages, mode="train", extract_parameters=extract_parameters
        )

    @server.tool(annotations=read_only)
    def match_log(
        log_message: str,
        full_search_strategy: FullSearchStrategy = "fallback",
        extract_parameters: bool = True,
    ) -> ParseResult:
        """Match one log line against learned clusters without changing the model."""
        return drain_service.match(log_message, full_search_strategy, extract_parameters)

    @server.tool(annotations=read_only)
    def match_logs(
        log_messages: list[str],
        full_search_strategy: FullSearchStrategy = "fallback",
        extract_parameters: bool = True,
    ) -> BatchResult:
        """Match a batch of log lines without changing the learned model."""
        return drain_service.process_many(
            log_messages,
            mode="match",
            full_search_strategy=full_search_strategy,
            extract_parameters=extract_parameters,
        )

    @server.tool(annotations=read_only)
    def list_templates(
        sort_by: SortBy = "cluster_id",
        descending: bool = False,
        limit: int = 100,
        offset: int = 0,
    ) -> TemplateList:
        """List learned log templates with sorting and pagination."""
        return drain_service.list_templates(sort_by, descending, limit, offset)

    @server.tool(annotations=read_only)
    def extract_log_parameters(
        log_template: str, log_message: str, exact_matching: bool = True
    ) -> ParameterExtractionResult:
        """Extract variable values from a log line using a Drain3 template."""
        return drain_service.extract_parameters(log_template, log_message, exact_matching)

    @server.tool(annotations=read_only)
    def get_stats() -> ServerStats:
        """Get aggregate model statistics and effective Drain3 settings."""
        return drain_service.stats()

    @server.tool(
        annotations=ToolAnnotations(
            readOnlyHint=False,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        )
    )
    def save_state() -> SaveResult:
        """Write an immediate snapshot of the learned model to configured persistence."""
        return drain_service.save()

    @server.resource("drain3://stats")
    def stats_resource() -> str:
        """Current Drain3 model statistics as JSON."""
        return drain_service.stats().model_dump_json(indent=2)

    @server.resource("drain3://templates")
    def templates_resource() -> str:
        """Up to the first 1000 learned templates as JSON."""
        return drain_service.list_templates(limit=1000).model_dump_json(indent=2)

    @server.resource("drain3://templates/{cluster_id}")
    def template_resource(cluster_id: int) -> str:
        """One learned template as JSON."""
        templates = drain_service.list_templates(limit=1000).templates
        for record in templates:
            if record.cluster_id == cluster_id:
                return record.model_dump_json(indent=2)
        return json.dumps({"error": f"cluster {cluster_id} not found"})

    return server


mcp = create_server()


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Drain3 Model Context Protocol server")
    parser.add_argument(
        "--transport",
        choices=("stdio", "streamable-http", "sse"),
        default="stdio",
        help="MCP transport (default: stdio)",
    )
    parser.add_argument("--host", default="127.0.0.1", help="HTTP bind host")
    parser.add_argument("--port", type=int, default=8000, help="HTTP bind port")
    return parser.parse_args()


def main() -> None:
    """Run the configured MCP transport."""
    args = _parse_args()
    transport: Literal["stdio", "streamable-http", "sse"] = args.transport
    if transport == "stdio":
        mcp.run()
    else:
        mcp.run(transport=transport, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
