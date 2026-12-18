ForgeCode V2 Model Gateway integration patch
============================================

This patch updates the existing ForgeCode Model Gateway configuration so you
can select either the base Qwen model or the registered ForgeCode V2 LoRA alias
without changing application code.

Files included:
- forgecode/core/config.py (replace)
- forgecode/api/main.py (replace)
- .env.example (replace; does NOT overwrite your private .env)
- tests/unit/test_config.py (replace)
- scripts/__init__.py (new)
- scripts/check_model_endpoint.py (new)

Apply by extracting this ZIP into the repository root and allowing the listed
files to be replaced. Keep your existing .env file; it is not included.

Then run from the repository root in the activated virtual environment:

    python -m pip install -e ".[dev]"
    python -m pytest tests/unit/test_config.py -q
    python -m ruff check forgecode/core/config.py forgecode/api/main.py tests/unit/test_config.py scripts
    python -m ruff format --check forgecode/core/config.py forgecode/api/main.py tests/unit/test_config.py scripts
    python -m basedpyright forgecode tests

To select the base model, put these values in .env:

    FORGECODE_MODEL_VARIANT=base
    FORGECODE_MODEL_NAME=Qwen/Qwen2.5-Coder-3B-Instruct
    FORGECODE_MODEL_V2_NAME=forgecode-v2

To select the fine-tuned V2 adapter, change only:

    FORGECODE_MODEL_VARIANT=forgecode_v2

The vLLM server must expose a model ID named exactly "forgecode-v2". The
configured model ID is checked with:

    python -m scripts.check_model_endpoint

This patch does not deploy a GPU endpoint or host the model. The inference
server must already be running and reachable at FORGECODE_MODEL_BASE_URL.

Example vLLM launch command (run on the Linux GPU inference host, not on
Windows PowerShell and not in the already-used QLoRA training environment):

    export VLLM_API_KEY='replace-with-a-long-random-secret'
    vllm serve Qwen/Qwen2.5-Coder-3B-Instruct \
      --host 0.0.0.0 \
      --port 8001 \
      --dtype half \
      --max-model-len 4096 \
      --gpu-memory-utilization 0.85 \
      --enable-lora \
      --max-lora-rank 16 \
      --lora-modules forgecode-v2=/absolute/path/to/adapter-folder \
      --api-key "$VLLM_API_KEY"

The adapter-folder path must directly contain adapter_config.json and
adapter_model.safetensors. The vLLM server registers the adapter under the
model ID "forgecode-v2". Use the same API key value in the private .env file.

Do not expose an unauthenticated or plain-HTTP inference port to the public
internet. Restrict access with a private network or a TLS reverse proxy and
firewall rules. The Windows ForgeCode API process must be able to reach the
resulting HTTPS endpoint.
