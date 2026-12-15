from typing import Annotated

from fastapi import APIRouter, Depends

from forgecode.api.dependencies import get_model_gateway
from forgecode.model_gateway.gateway import ModelGateway
from forgecode.model_gateway.schemas import (
    CompletionRequest,
    ModelResponse,
)

router = APIRouter(tags=["Model"])


@router.post(
    "/chat/completions",
    response_model=ModelResponse,
)
async def create_completion(
    request: CompletionRequest,
    gateway: Annotated[
        ModelGateway,
        Depends(get_model_gateway),
    ],
) -> ModelResponse:
    """Generate a model completion."""

    return await gateway.complete(request)
