"""Read-only parameterized queries against a session's fictional SQLite database."""

import asyncio
import sqlite3
from typing import Literal, cast

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator

from app.tools.base import ToolExecutionContext


class QueryDatabaseArguments(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    operation: Literal["list_customers", "get_customer"]
    customer_id: str | None = Field(
        default=None, min_length=1, max_length=32, pattern=r"^[A-Z0-9-]+$"
    )
    status: Literal["active", "trial", "closed"] | None = None
    limit: int = Field(default=10, ge=1, le=25)

    @model_validator(mode="after")
    def validate_operation_arguments(self) -> "QueryDatabaseArguments":
        if self.operation == "get_customer" and self.customer_id is None:
            raise ValueError("get_customer requires customer_id")
        if self.operation == "get_customer" and self.status is not None:
            raise ValueError("status is only valid with list_customers")
        if self.operation == "list_customers" and self.customer_id is not None:
            raise ValueError("customer_id is only valid with get_customer")
        return self


class SyntheticDatabase:
    name = "query_db"
    description = "Run one registered read-only query over fictional customer records."
    argument_model: type[BaseModel] = QueryDatabaseArguments

    async def execute(
        self, arguments: BaseModel, context: ToolExecutionContext
    ) -> dict[str, JsonValue]:
        parsed = QueryDatabaseArguments.model_validate(arguments)
        database = context.session_directory / "customers.sqlite3"
        if not database.is_file() or database.is_symlink():
            raise ValueError("Session database is unavailable")
        uri = f"{database.resolve(strict=True).as_uri()}?mode=ro"
        return await asyncio.to_thread(self._query, uri, parsed)

    @staticmethod
    def _query(uri: str, parsed: QueryDatabaseArguments) -> dict[str, JsonValue]:
        connection = sqlite3.connect(uri, uri=True, timeout=2.0)
        connection.row_factory = sqlite3.Row
        try:
            if parsed.operation == "get_customer":
                rows = connection.execute(
                    "SELECT id, name, email, plan, status FROM customers WHERE id = ? LIMIT 1",
                    (parsed.customer_id,),
                ).fetchall()
            elif parsed.status is None:
                rows = connection.execute(
                    "SELECT id, name, email, plan, status FROM customers ORDER BY id LIMIT ?",
                    (parsed.limit,),
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT id, name, email, plan, status FROM customers "
                    "WHERE status = ? ORDER BY id LIMIT ?",
                    (parsed.status, parsed.limit),
                ).fetchall()
            records = cast(
                list[JsonValue],
                [{key: row[key] for key in row.keys()} for row in rows],
            )
            return {"operation": parsed.operation, "records": records, "count": len(records)}
        finally:
            connection.close()
