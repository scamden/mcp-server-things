"""Checklist write receipts at the public Things MCP tool boundary."""

from unittest.mock import AsyncMock, MagicMock

import pytest
from fastmcp import Client

from things_mcp.server import ThingsMCPServer


@pytest.mark.asyncio
async def test_append_reports_verified_only_after_exact_task_readback():
    server = ThingsMCPServer()
    tools = MagicMock()
    tools.get_todo_by_id = AsyncMock(
        side_effect=[
            {
                "uuid": "task-1",
                "type": "to-do",
                "checklist": [{"title": "Seed", "status": "incomplete"}],
            },
            {
                "uuid": "task-1",
                "type": "to-do",
                "checklist": [
                    {"title": "Seed", "status": "incomplete"},
                    {"title": "New", "status": "incomplete"},
                ],
            },
        ]
    )
    tools.add_checklist_items = AsyncMock(
        return_value={"success": True, "items_added": 1}
    )
    server.tools = tools

    async with Client(server.mcp) as client:
        result = await client.call_tool(
            "add_checklist_items", {"todo_id": "task-1", "items": ["New"]}
        )

    assert result.structured_content["verified"] is True
    assert result.structured_content["success"] is True
    assert tools.get_todo_by_id.await_count == 2
    tools.add_checklist_items.assert_awaited_once_with(todo_id="task-1", items=["New"])


@pytest.mark.asyncio
async def test_append_rejects_total_above_things_limit_before_write():
    server = ThingsMCPServer()
    assert server.config.max_checklist_items == 100
    tools = MagicMock()
    tools.get_todo_by_id = AsyncMock(
        return_value={
            "uuid": "task-1",
            "type": "to-do",
            "checklist": [
                {"title": f"Step {index}", "status": "incomplete"}
                for index in range(100)
            ],
        }
    )
    tools.add_checklist_items = AsyncMock()
    server.tools = tools

    async with Client(server.mcp) as client:
        result = await client.call_tool(
            "add_checklist_items", {"todo_id": "task-1", "items": ["Extra"]}
        )

    assert result.structured_content["error"] == "VALIDATION_ERROR"
    tools.add_checklist_items.assert_not_awaited()


@pytest.mark.asyncio
async def test_prepend_rejects_total_above_things_limit_before_write():
    server = ThingsMCPServer()
    tools = MagicMock()
    tools.get_todo_by_id = AsyncMock(
        return_value={
            "uuid": "task-1",
            "type": "to-do",
            "checklist": [
                {"title": f"Step {index}", "status": "incomplete"}
                for index in range(99)
            ],
        }
    )
    tools.prepend_checklist_items = AsyncMock()
    server.tools = tools

    async with Client(server.mcp) as client:
        result = await client.call_tool(
            "prepend_checklist_items",
            {
                "todo_id": "task-1",
                "items": ["One", "Two"],
            },
        )

    assert result.structured_content["error"] == "VALIDATION_ERROR"
    tools.prepend_checklist_items.assert_not_awaited()


@pytest.mark.asyncio
async def test_prepend_preserves_existing_item_state_and_verifies_order():
    server = ThingsMCPServer()
    tools = MagicMock()
    old = {"title": "Done", "status": "completed"}
    new = {"title": "First", "status": "incomplete"}
    tools.get_todo_by_id = AsyncMock(
        side_effect=[
            {"uuid": "task-1", "type": "to-do", "checklist": [old]},
            {"uuid": "task-1", "type": "to-do", "checklist": [new, old]},
        ]
    )
    tools.prepend_checklist_items = AsyncMock(
        return_value={"success": True, "items_added": 1}
    )
    server.tools = tools

    async with Client(server.mcp) as client:
        result = await client.call_tool(
            "prepend_checklist_items", {"todo_id": "task-1", "items": ["First"]}
        )

    assert result.structured_content["verified"] is True
    assert tools.get_todo_by_id.await_count == 2
    tools.prepend_checklist_items.assert_awaited_once_with(
        todo_id="task-1", items=["First"]
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("replacement", [["Fresh"], []])
async def test_replace_confirms_final_checklist_including_clear(replacement):
    server = ThingsMCPServer()
    tools = MagicMock()
    tools.get_todo_by_id = AsyncMock(
        side_effect=[
            {
                "uuid": "task-1",
                "type": "to-do",
                "checklist": [{"title": "Old", "status": "completed"}],
            },
            {
                "uuid": "task-1",
                "type": "to-do",
                "checklist": [
                    {"title": title, "status": "incomplete"} for title in replacement
                ],
            },
        ]
    )
    tools.replace_checklist_items = AsyncMock(return_value={"success": True})
    server.tools = tools

    async with Client(server.mcp) as client:
        result = await client.call_tool(
            "replace_checklist_items",
            {
                "todo_id": "task-1",
                "items": replacement,
            },
        )

    assert result.structured_content["verified"] is True
    tools.replace_checklist_items.assert_awaited_once_with(
        todo_id="task-1", items=replacement
    )


@pytest.mark.asyncio
async def test_unknown_checklist_target_does_not_write():
    server = ThingsMCPServer()
    tools = MagicMock()
    tools.get_todo_by_id = AsyncMock(side_effect=ValueError("Todo not found"))
    tools.add_checklist_items = AsyncMock()
    server.tools = tools

    async with Client(server.mcp) as client:
        result = await client.call_tool(
            "add_checklist_items", {"todo_id": "missing", "items": ["Step"]}
        )

    assert result.structured_content["error"] == "NOT_FOUND"
    tools.add_checklist_items.assert_not_awaited()


@pytest.mark.asyncio
async def test_mismatched_preflight_id_does_not_write():
    server = ThingsMCPServer()
    tools = MagicMock()
    tools.get_todo_by_id = AsyncMock(
        return_value={
            "uuid": "other-task",
            "type": "to-do",
            "checklist": [],
        }
    )
    tools.add_checklist_items = AsyncMock()
    server.tools = tools

    async with Client(server.mcp) as client:
        result = await client.call_tool(
            "add_checklist_items",
            {
                "todo_id": "task-1",
                "items": ["Step"],
            },
        )

    assert result.structured_content["error"] == "CHECKLIST_READ_FAILED"
    tools.add_checklist_items.assert_not_awaited()


@pytest.mark.asyncio
async def test_failed_checklist_url_does_not_claim_verification_or_retry():
    server = ThingsMCPServer()
    tools = MagicMock()
    tools.get_todo_by_id = AsyncMock(
        return_value={"uuid": "task-1", "type": "to-do", "checklist": []}
    )
    tools.add_checklist_items = AsyncMock(
        return_value={"success": False, "error": "AUTH_TOKEN_NOT_CONFIGURED"}
    )
    server.tools = tools

    async with Client(server.mcp) as client:
        result = await client.call_tool(
            "add_checklist_items", {"todo_id": "task-1", "items": ["Step"]}
        )

    assert result.structured_content["error"] == "AUTH_TOKEN_NOT_CONFIGURED"
    assert "verified" not in result.structured_content
    assert tools.get_todo_by_id.await_count == 1
    tools.add_checklist_items.assert_awaited_once()


@pytest.mark.asyncio
async def test_unconfirmed_checklist_write_requires_inspection_without_replay():
    server = ThingsMCPServer()
    tools = MagicMock()
    tools.get_todo_by_id = AsyncMock(
        return_value={"uuid": "task-1", "type": "to-do", "checklist": []}
    )
    tools.add_checklist_items = AsyncMock(
        return_value={"success": True, "items_added": 1}
    )
    server.tools = tools

    async with Client(server.mcp) as client:
        result = await client.call_tool(
            "add_checklist_items", {"todo_id": "task-1", "items": ["Step"]}
        )

    assert result.structured_content["error"] == "CHECKLIST_UNCONFIRMED"
    assert result.structured_content["success"] is False
    assert "before retrying" in result.structured_content["message"]
    tools.add_checklist_items.assert_awaited_once()


@pytest.mark.asyncio
async def test_create_confirms_initial_checklist_and_deadline_on_returned_task():
    server = ThingsMCPServer()
    tools = MagicMock()
    tools.tag_validation_service = None
    tools.add_todo = AsyncMock(
        return_value={"success": True, "todo_id": "task-1", "checklist_count": 2}
    )
    tools.get_todo_by_id = AsyncMock(
        return_value={
            "uuid": "task-1",
            "type": "to-do",
            "dueDate": "2027-01-15",
            "checklist": [
                {"title": "One", "status": "incomplete"},
                {"title": "Two", "status": "incomplete"},
            ],
        }
    )
    server.tools = tools

    async with Client(server.mcp) as client:
        result = await client.call_tool(
            "add_todo",
            {
                "title": "Prepare filing",
                "deadline": "2027-01-15",
                "checklist_items": ["One", "Two"],
            },
        )

    assert result.structured_content["verified"] is True
    tools.add_todo.assert_awaited_once()
    tools.get_todo_by_id.assert_awaited_with("task-1")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "tool_name,kwargs",
    [
        ("add_checklist_items", {"todo_id": "task-1", "items": ["One\nTwo"]}),
        ("prepend_checklist_items", {"todo_id": "task-1", "items": ["One\rTwo"]}),
        ("replace_checklist_items", {"todo_id": "task-1", "items": ["One\nTwo"]}),
        ("add_todo", {"title": "Task", "checklist_items": ["One\rTwo"]}),
    ],
)
async def test_checklist_line_break_is_rejected_before_write(tool_name, kwargs):
    server = ThingsMCPServer()
    tools = MagicMock()
    tools.get_todo_by_id = AsyncMock()
    tools.add_todo = AsyncMock()
    tools.add_checklist_items = AsyncMock()
    tools.prepend_checklist_items = AsyncMock()
    tools.replace_checklist_items = AsyncMock()
    server.tools = tools

    async with Client(server.mcp) as client:
        result = await client.call_tool(tool_name, kwargs)

    assert result.structured_content["error"] == "VALIDATION_ERROR"
    tools.get_todo_by_id.assert_not_awaited()
    tools.add_todo.assert_not_awaited()
    tools.add_checklist_items.assert_not_awaited()
    tools.prepend_checklist_items.assert_not_awaited()
    tools.replace_checklist_items.assert_not_awaited()


@pytest.mark.asyncio
async def test_create_reports_deadline_unconfirmed_with_created_id():
    server = ThingsMCPServer()
    tools = MagicMock()
    tools.tag_validation_service = None
    tools.add_todo = AsyncMock(return_value={"success": True, "todo_id": "task-1"})
    tools.get_todo_by_id = AsyncMock(
        return_value={
            "uuid": "task-1",
            "type": "to-do",
            "dueDate": None,
            "checklist": [{"title": "One", "status": "incomplete"}],
        }
    )
    server.tools = tools

    async with Client(server.mcp) as client:
        result = await client.call_tool(
            "add_todo",
            {
                "title": "Task",
                "deadline": "2027-01-15",
                "checklist_items": ["One"],
            },
        )

    assert result.structured_content["error"] == "DEADLINE_UNCONFIRMED"
    assert result.structured_content["item_id"] == "task-1"
    assert result.structured_content["unconfirmed_fields"] == ["deadline"]
    assert "before retrying" in result.structured_content["message"]
    tools.add_todo.assert_awaited_once()


@pytest.mark.asyncio
async def test_create_rejects_initial_checklist_above_limit_before_write():
    server = ThingsMCPServer()
    tools = MagicMock()
    tools.add_todo = AsyncMock()
    server.tools = tools

    async with Client(server.mcp) as client:
        result = await client.call_tool(
            "add_todo",
            {
                "title": "Task",
                "checklist_items": [f"Step {index}" for index in range(101)],
            },
        )

    assert result.structured_content["error"] == "VALIDATION_ERROR"
    tools.add_todo.assert_not_awaited()


@pytest.mark.asyncio
async def test_create_reports_both_unconfirmed_fields_without_replay():
    server = ThingsMCPServer()
    tools = MagicMock()
    tools.tag_validation_service = None
    tools.add_todo = AsyncMock(return_value={"success": True, "todo_id": "task-1"})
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
        result = await client.call_tool(
            "add_todo",
            {
                "title": "Task",
                "deadline": "2027-01-15",
                "checklist_items": ["One"],
            },
        )

    assert result.structured_content["error"] == "CHECKLIST_UNCONFIRMED"
    assert result.structured_content["item_id"] == "task-1"
    assert result.structured_content["unconfirmed_fields"] == ["deadline", "checklist"]
    tools.add_todo.assert_awaited_once()
