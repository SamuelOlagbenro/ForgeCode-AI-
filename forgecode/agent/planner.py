import json

from pydantic import ValidationError

from forgecode.agent.prompts import PLANNER_SYSTEM_PROMPT
from forgecode.agent.schemas import TaskPlan
from forgecode.model_gateway.gateway import ModelGateway
from forgecode.model_gateway.schemas import (
    ChatMessage,
    CompletionRequest,
)


class PlanningError(Exception):
    """Raised when ForgeAgent cannot generate a valid task plan."""


class TaskPlanner:
    """Generate structured software engineering plans."""

    def __init__(self, gateway: ModelGateway) -> None:
        self.gateway = gateway

    async def create_plan(self, task: str) -> TaskPlan:
        """Generate and validate an implementation plan."""

        task = task.strip()

        if not task:
            raise ValueError("Task description cannot be empty.")

        request = CompletionRequest(
            messages=[
                ChatMessage(
                    role="system",
                    content=PLANNER_SYSTEM_PROMPT,
                ),
                ChatMessage(
                    role="user",
                    content=f"Create an implementation plan for this task:\n{task}",
                ),
            ],
            temperature=0.2,
            max_tokens=2048,
        )

        try:
            response = await self.gateway.complete(request)

            plan_data = json.loads(response.content)

            return TaskPlan.model_validate(plan_data)

        except (json.JSONDecodeError, ValidationError) as exc:
            raise PlanningError(
                "ForgeAgent received an invalid implementation plan."
            ) from exc

        except Exception as exc:
            raise PlanningError(
                "ForgeAgent could not generate an implementation plan."
            ) from exc