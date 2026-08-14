import pytest
from mcp import Client

from drain3_mcp_server.server import create_server
from drain3_mcp_server.service import Drain3Service


@pytest.mark.asyncio
async def test_mcp_tools_are_registered_and_callable(service: Drain3Service) -> None:
    server = create_server(service)

    async with Client(server) as client:
        tools = await client.list_tools()
        tool_names = {tool.name for tool in tools.tools}
        assert {
            "train_log",
            "train_logs",
            "match_log",
            "match_logs",
            "list_templates",
            "extract_log_parameters",
            "get_stats",
            "save_state",
        } <= tool_names

        train_result = await client.call_tool(
            "train_log", {"log_message": "task 123 completed"}
        )
        assert train_result.structured_content["matched"] is True

        match_result = await client.call_tool(
            "match_log", {"log_message": "task 456 completed"}
        )
        assert match_result.structured_content["template"] == "task <NUM> completed"


@pytest.mark.asyncio
async def test_mcp_resources_are_readable(service: Drain3Service) -> None:
    service.train("download 17 finished")
    server = create_server(service)

    async with Client(server) as client:
        result = await client.read_resource("drain3://stats")

    assert '"cluster_count": 1' in result.contents[0].text

