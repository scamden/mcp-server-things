"""Deadline write receipts at the public Things MCP tool boundary."""

from unittest.mock import AsyncMock, MagicMock

import pytest
from fastmcp import Client

from things_mcp.server import ThingsMCPServer


@pytest.mark.asyncio
async def test_clear_task_deadline_confirms_exact_task_has_no_due_date():
    server = ThingsMCPServer()
    tools = MagicMock()
    tools.tag_validation_service = None
    tools.update_todo = AsyncMock(
        return_value={"success": True, "message": "Todo updated"}
    )
    tools.get_todo_by_id = AsyncMock(
        return_value={
            "uuid": "task-1",
            "type": "to-do",
            "dueDate": None,
            "checklist": [],
        }
    )
    server.tools = tools

    async with Client(server.mcp) as client:
        result = await client.call_tool("update_todo", {"id": "task-1", "deadline": ""})

    assert result.structured_content["verified"] is True
    tools.update_todo.assert_awaited_once()
    tools.get_todo_by_id.assert_awaited_with("task-1")


@pytest.mark.asyncio
async def test_set_project_deadline_confirms_exact_project():
    server = ThingsMCPServer()
    tools = MagicMock()
    tools.update_project = AsyncMock(
        return_value={"success": True, "message": "Project updated"}
    )
    tools.get_todo_by_id = AsyncMock(
        return_value={
            "uuid": "project-1",
            "type": "project",
            "dueDate": "2027-02-01",
        }
    )
    server.tools = tools

    async with Client(server.mcp) as client:
        result = await client.call_tool(
            "update_project", {"id": "project-1", "deadline": "2027-02-01"}
        )

    assert result.structured_content["verified"] is True
    tools.update_project.assert_awaited_once()
    tools.get_todo_by_id.assert_awaited_with("project-1")


@pytest.mark.asyncio
async def test_create_project_deadline_confirms_returned_project():
    server = ThingsMCPServer()
    tools = MagicMock()
    tools.add_project = AsyncMock(
        return_value={"success": True, "project_id": "project-1"}
    )
    tools.get_todo_by_id = AsyncMock(
        return_value={
            "uuid": "project-1",
            "type": "project",
            "dueDate": "2027-02-01",
        }
    )
    server.tools = tools

    async with Client(server.mcp) as client:
        result = await client.call_tool(
            "add_project", {"title": "Annual filing", "deadline": "2027-02-01"}
        )

    assert result.structured_content["verified"] is True
    tools.add_project.assert_awaited_once()
    tools.get_todo_by_id.assert_awaited_with("project-1")


@pytest.mark.asyncio
async def test_unconfirmed_project_deadline_preserves_id_and_does_not_replay():
    server = ThingsMCPServer()
    tools = MagicMock()
    tools.update_project = AsyncMock(
        return_value={"success": True, "message": "Project updated"}
    )
    tools.get_todo_by_id = AsyncMock(
        return_value={
            "uuid": "project-1",
            "type": "project",
            "dueDate": None,
        }
    )
    server.tools = tools

    async with Client(server.mcp) as client:
        result = await client.call_tool(
            "update_project",
            {
                "id": "project-1",
                "deadline": "2027-02-01",
            },
        )

    assert result.structured_content["error"] == "DEADLINE_UNCONFIRMED"
    assert result.structured_content["item_id"] == "project-1"
    assert result.structured_content["unconfirmed_fields"] == ["deadline"]
    tools.update_project.assert_awaited_once()
