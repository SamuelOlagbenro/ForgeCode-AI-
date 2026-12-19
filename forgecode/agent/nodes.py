from typing import Any

from forgecode.agent.planner import PlanningError, TaskPlanner
from forgecode.agent.state import AgentState
from forgecode.model_gateway.gateway import ModelGateway


def create_agent_nodes(gateway: ModelGateway) -> dict[str, Any]:
    """Create ForgeAgent nodes using the configured model gateway."""

    planner = TaskPlanner(gateway)

    async def planning_node(state: AgentState) -> dict[str, Any]:
        """Generate an implementation plan."""

        try:
            plan = await planner.create_plan(state["task"])

            return {
                "plan": plan.model_dump(),
                "status": "validating",
                "validation_errors": [],
                "error": None,
            }

        except (PlanningError, ValueError) as exc:
            return {
                "plan": None,
                "status": "failed",
                "error": str(exc),
            }

    async def validation_node(state: AgentState) -> dict[str, Any]:
        """Validate the generated implementation plan."""

        plan = state.get("plan")

        if not plan:
            return {
                "status": "failed",
                "validation_errors": ["No implementation plan was generated."],
            }

        errors: list[str] = []

        if not plan.get("objective"):
            errors.append("Plan objective is missing.")

        steps = plan.get("steps", [])

        if not steps:
            errors.append("Implementation plan contains no steps.")

        for index, step in enumerate(steps, start=1):
            if not step.get("title"):
                errors.append(f"Step {index} has no title.")

            if not step.get("description"):
                errors.append(f"Step {index} has no description.")

        if errors:
            return {
                "status": "failed",
                "validation_errors": errors,
            }

        return {
            "status": "awaiting_approval",
            "validation_errors": [],
        }

    return {
        "planning": planning_node,
        "validation": validation_node,
    }