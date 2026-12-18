"""Check that the configured OpenAI-compatible model ID is served."""

from __future__ import annotations

import asyncio

from openai import APIError, AsyncOpenAI

from forgecode.core.config import Settings


async def main() -> int:
    settings = Settings()
    client = AsyncOpenAI(
        base_url=settings.model_base_url,
        api_key=settings.model_api_key.get_secret_value(),
        timeout=settings.model_timeout_seconds,
        max_retries=0,
    )

    try:
        models = await client.models.list()
    except APIError as exc:
        print(f"Model endpoint check failed: {exc.__class__.__name__}: {exc}")
        return 1
    finally:
        await client.close()

    available_ids = sorted(model.id for model in models.data)
    expected_id = settings.active_model_name

    print(f"Endpoint: {settings.model_base_url}")
    print(f"Configured variant: {settings.model_variant}")
    print(f"Expected model ID: {expected_id}")
    print("Models exposed by server:")
    for model_id in available_ids:
        print(f"  - {model_id}")

    if expected_id not in available_ids:
        print("\nFAILED: configured model ID is not exposed by the server.")
        return 2

    print("\nPASSED: configured model ID is available.")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
