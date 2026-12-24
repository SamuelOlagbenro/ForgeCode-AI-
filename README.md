<div align="center">

# ForgeCode AI

### An Autonomous AI Software Engineering Agent

**From repository understanding and code generation to approval-gated execution and test analysis.**

[![CI](https://github.com/SamuelOlagbenro/ForgeCode-AI-/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/SamuelOlagbenro/ForgeCode-AI-/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/Python-3.11%E2%80%933.14-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![License](https://img.shields.io/github/license/SamuelOlagbenro/ForgeCode-AI-?style=flat-square)](LICENSE)
[![Stage 9](https://img.shields.io/badge/Stage%209-Complete-2ea44f?style=flat-square)](#implementation-status)
[![Next milestone](https://img.shields.io/badge/Next-Stage%2010%20Self--Correction-7856ff?style=flat-square)](#roadmap)

</div>

---

## Overview

ForgeCode AI is an open-source project exploring autonomous software engineering with fine-tuned open-source language models, agentic workflows, repository intelligence, and controlled tool execution.

The project is designed to do more than generate isolated code snippets. ForgeCode AI can inspect a repository, plan an engineering task, prepare single-file or multi-file changes, request human approval, execute commands in an isolated Docker runtime, and interpret test results.

**Current milestone:** Stage 9 — Autonomous Testing and Failure Analysis is complete and merged into `main`.

**Next milestone:** Stage 10 — Autonomous Self-Correction and Engineering Loops. This is the next planned development stage; iterative autonomous correction is not yet presented as an implemented capability.

> ForgeCode AI is an experimental engineering project under active development.

## Technology Stack

### Application and Agent Orchestration

![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)
![Pydantic](https://img.shields.io/badge/Pydantic-E92063?style=flat-square&logo=pydantic&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-1C3C3C?style=flat-square&logo=langchain&logoColor=white)
![LangChain Core](https://img.shields.io/badge/LangChain%20Core-1C3C3C?style=flat-square&logo=langchain&logoColor=white)
![OpenAI API](https://img.shields.io/badge/OpenAI%20API-412991?style=flat-square&logo=openai&logoColor=white)

### Model Engineering and Fine-Tuning

![PyTorch](https://img.shields.io/badge/PyTorch-EE4C2C?style=flat-square&logo=pytorch&logoColor=white)
![Hugging Face](https://img.shields.io/badge/Hugging%20Face-FFD21E?style=flat-square&logo=huggingface&logoColor=black)
![Transformers](https://img.shields.io/badge/Transformers-FFD21E?style=flat-square&logo=huggingface&logoColor=black)
![PEFT](https://img.shields.io/badge/PEFT-6B4FBB?style=flat-square)
![QLoRA](https://img.shields.io/badge/QLoRA-6B4FBB?style=flat-square)
![TRL](https://img.shields.io/badge/TRL-6B4FBB?style=flat-square)
![BitsAndBytes](https://img.shields.io/badge/BitsAndBytes-6B4FBB?style=flat-square)
![Google Colab](https://img.shields.io/badge/Google%20Colab-F9AB00?style=flat-square&logo=googlecolab&logoColor=black)

### Runtime, Testing, and Engineering Quality

![Docker](https://img.shields.io/badge/Docker-2496ED?style=flat-square&logo=docker&logoColor=white)
![Pytest](https://img.shields.io/badge/Pytest-0A9EDC?style=flat-square&logo=pytest&logoColor=white)
![Ruff](https://img.shields.io/badge/Ruff-D7FF64?style=flat-square&logo=ruff&logoColor=black)
![BasedPyright](https://img.shields.io/badge/Type%20Checking-BasedPyright-3178C6?style=flat-square)
![GitHub Actions](https://img.shields.io/badge/GitHub%20Actions-2088FF?style=flat-square&logo=githubactions&logoColor=white)
![Git](https://img.shields.io/badge/Git-F05032?style=flat-square&logo=git&logoColor=white)

### Planned Infrastructure

The badge groups distinguish the application/runtime stack, the model-training toolchain, and future infrastructure. The training tools support the fine-tuning workflow; they are not all required to run the API. The following technologies are candidates for future infrastructure work and are **not represented as deployed project dependencies**.

![AWS](https://img.shields.io/badge/AWS-Planned-232F3E?style=flat-square&logo=amazonwebservices&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-Planned-4169E1?style=flat-square&logo=postgresql&logoColor=white)
![Redis](https://img.shields.io/badge/Redis-Planned-DC382D?style=flat-square&logo=redis&logoColor=white)
![Qdrant](https://img.shields.io/badge/Qdrant-Planned-DC244C?style=flat-square)

## Product Capabilities

| Capability | Current implementation |
| --- | --- |
| Agent orchestration | LangGraph workflow for planning, approvals, editing, execution, and testing |
| Model access | Centralized model gateway and provider abstraction |
| Repository intelligence | Repository metadata analysis and selected source retrieval |
| Code editing | Approval-gated single-file and multi-file edit proposals |
| Execution runtime | Docker-based isolated command execution with resource limits |
| Test discovery | Discovers conventional pytest test files in the workspace |
| Test execution | Prepares bounded pytest requests and requires separate human approval |
| Test diagnostics | Parses pytest summaries, failures, collection errors, and traceback details |
| Failure analysis | Deterministic failure categorization with evidence and investigation guidance |
| Self-correction | Next milestone; bounded correction and rerun loops are not yet implemented |
| Developer interface | Planned |
| Cloud deployment | Planned |

## Architecture

The diagram below reflects the implemented workflow through Stage 9. The autonomous self-correction loop is a future stage.

```mermaid
flowchart TD
    DEV[Developer / API Client] --> API[FastAPI Application]
    API --> AGENT[ForgeAgent - LangGraph]

    AGENT --> PLAN[Task Planning]
    AGENT --> MODEL[Model Gateway]
    MODEL --> LLM[Configured Coding Model]

    AGENT --> REPO[Repository Intelligence]
    REPO --> CONTEXT[Repository Context and Source Retrieval]

    AGENT --> EDIT[Single-file and Multi-file Editing]
    EDIT --> EDIT_APPROVAL[Human Edit Approval]
    EDIT_APPROVAL --> APPLY[Workspace Edit Application]

    APPLY --> DISCOVERY[Test Discovery]
    DISCOVERY --> PREP[Test Execution Preparation]
    PREP --> TEST_APPROVAL[Separate Human Test Approval]
    TEST_APPROVAL --> DOCKER[Isolated Docker Runtime]
    DOCKER --> PARSER[Pytest Result Parser]
    PARSER --> ANALYZER[Failure Analyzer]
    ANALYZER --> REPORT[Structured Test Diagnostics]

    AGENT --> STATE[Workflow State and Checkpoints]

    REPORT -. Stage 10 .-> SELF[Planned Self-Correction Loop]
```

### Core Components

| Component | Responsibility |
| --- | --- |
| `ForgeAgent` | LangGraph orchestration, planning, workflow state, and approval routing |
| `ModelGateway` | Provider-independent access to configured language models |
| Repository Intelligence | Workspace analysis and relevant source-code retrieval |
| Editing Tools | Validated single-file and multi-file edit proposals |
| `ForgeRuntime` | Restricted Docker-based command execution |
| Testing Subsystem | Test discovery, execution preparation, result parsing, and failure analysis |
| `ForgeStudio` | Planned developer-facing workspace interface |

## Implementation Status

### Completed

- FastAPI application foundation, centralized configuration, and health endpoints.
- Structured logging and request ID middleware.
- Centralized model gateway and inference abstraction.
- Qwen2.5-Coder-3B-Instruct QLoRA fine-tuning workflow and training setup.
- LangGraph agent orchestration and human approval workflows.
- Repository indexing, metadata analysis, and selected source-code retrieval.
- Workspace-aware filesystem tools and path validation.
- Approval-gated single-file code editing.
- Multi-file edit proposals, preview, approval, and application workflow.
- Docker-based isolated command execution.
- Command validation and allowlisting.
- Non-root containers, disabled networking, read-only workspace mounts, and bounded execution resources.
- Container cleanup after completion, timeout, and task cancellation.
- Automated pytest discovery and validated test execution preparation.
- Separate human approval before discovered tests are executed.
- Pytest result parsing and deterministic failure analysis.
- GitHub Actions CI for Python 3.11, 3.12, 3.13, and 3.14.
- Ruff linting and BasedPyright type checking.

### Next: Stage 10 — Autonomous Self-Correction

The next development stage will build controlled engineering loops around the existing test and failure-analysis workflow. Planned work includes:

- Convert test diagnostics into bounded corrective task context.
- Generate focused correction proposals rather than applying unreviewed changes.
- Preserve human approval for corrective edits.
- Apply approved corrections through the existing workspace editing safeguards.
- Rerun relevant tests after each accepted correction.
- Enforce maximum iteration, time, and execution budgets.
- Stop and escalate when progress stalls or safety checks fail.
- Record iteration history and final engineering outcomes.

### Later Roadmap

- Evaluation benchmarks and observability for agent quality and reliability.
- Persistent task memory and durable checkpointing enhancements.
- ForgeStudio developer interface.
- AWS deployment and production infrastructure.
- Additional developer workflow integrations.

## Model Fine-Tuning Strategy

ForgeCode AI explores adapting an open-source coding model rather than training a foundation model from scratch.

**Initial model:** `Qwen2.5-Coder-3B-Instruct`

The initial training approach is supervised fine-tuning with Quantized Low-Rank Adaptation (QLoRA).

**Training stack:**

- PyTorch
- Hugging Face Transformers and Datasets
- TRL
- PEFT
- BitsAndBytes
- Google Colab for initial GPU experimentation

The intended training data covers code generation, debugging, unit-test generation, software architecture, code review, secure coding, and engineering instruction following. Model improvements should be reported only after evaluation against the original base model.

## Getting Started

### Prerequisites

- Python 3.11–3.14
- Git
- Docker Desktop or Docker Engine for isolated execution
- Visual Studio Code (recommended)

### Clone the Repository

```bash
git clone https://github.com/SamuelOlagbenro/ForgeCode-AI-.git
cd ForgeCode-AI-
```

### Create and Activate a Virtual Environment

**Windows PowerShell**

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**Linux / macOS**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### Install the Project and Development Dependencies

```bash
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

### Configure Environment Variables

Copy `.env.example` to `.env` and provide the values required by your local setup.

```powershell
Copy-Item .env.example .env
```

Do not commit `.env`, credentials, API keys, or other secrets.

### Run the API

```bash
python -m uvicorn forgecode.api.main:app --reload
```

The API is available at `http://127.0.0.1:8000`.

Interactive API documentation: `http://127.0.0.1:8000/docs`.

## Testing and Code Quality

Run the complete test suite:

```bash
python -m pytest -q
```

Run Ruff:

```bash
python -m ruff check forgecode/ tests/
```

Check formatting:

```bash
python -m ruff format --check .
```

Run static type checking:

```bash
python -m basedpyright
```

GitHub Actions runs the test suite across Python 3.11–3.14 and runs Ruff and BasedPyright in a dedicated quality job.

## API Health Endpoints

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/health/live` | Application liveness |
| `GET` | `/health/ready` | Application readiness |

Example:

```bash
curl http://127.0.0.1:8000/health/live
```

## Repository Structure

```text
ForgeCode-AI-/
├── forgecode/
│   ├── agent/             # LangGraph workflow, planner, and code generation
│   ├── api/               # FastAPI application and endpoints
│   ├── core/              # Configuration, logging, and shared exceptions
│   ├── model_gateway/     # Model provider abstraction
│   ├── models/            # Model-related components
│   ├── repository/        # Repository context and source retrieval
│   ├── runtime/           # Docker execution and command validation
│   ├── testing/           # Discovery, runner, parser, and failure analysis
│   └── tools/              # Workspace and editing tools
├── tests/
│   ├── integration/
│   └── unit/
├── training/              # Fine-tuning and evaluation workflows
├── notebooks/             # Experiment notebooks
├── configs/               # Project configuration
├── .github/workflows/     # CI workflows
├── .dockerignore
├── .env.example
├── pyproject.toml
└── requirements-colab.txt
```

## Security Model

Generated or developer-supplied commands are executed through a restricted Docker runtime. Current controls include:

- Non-root container execution.
- Disabled container networking.
- Read-only container filesystem and workspace mount.
- Dropped Linux capabilities and `no-new-privileges`.
- CPU, memory, process, timeout, and output limits.
- Sanitized workspace snapshots that exclude sensitive files.
- Command allowlisting and workspace path validation.
- Container cleanup after completion, timeout, or cancellation.
- Human approval before execution.

These controls reduce execution risk but do not guarantee complete isolation. Docker shares the host kernel; additional hardening is required before unrestricted production use. ForgeCode AI remains experimental and should be run only in environments where the operator understands the risks of executing code.

## Engineering Principles

- Modular, maintainable architecture.
- Separation of application logic and infrastructure.
- Type-safe Python development.
- Automated tests and static quality checks.
- Explicit approval gates for sensitive operations.
- Bounded execution and resource budgets.
- Reproducible model-training experiments.
- Evidence-based failure analysis.
- Model-provider abstraction.

## Roadmap

| Stage | Focus | Status |
| --- | --- | --- |
| 1 | Project foundation | Completed |
| 2 | Core application infrastructure | Completed |
| 3 | Model gateway | Completed |
| 4 | QLoRA fine-tuning workflow | Completed |
| 5 | LangGraph agent architecture | Completed |
| 6 | Repository intelligence | Completed |
| 7 | Secure execution runtime | Completed |
| 8 | Multi-file editing engine | Completed |
| 9 | Autonomous testing and failure analysis | **Completed — merged into `main`** |
| 10 | Autonomous self-correction and engineering loops | **Next** |
| 11 | Evaluation and observability | Planned |
| 12 | Developer interface (ForgeStudio) | Planned |
| 13 | AWS deployment and production infrastructure | Planned |

## Contributing

Contributions, ideas, and constructive feedback are welcome.

For substantial changes:

1. Create a feature branch.
2. Implement the change and add or update tests.
3. Run the project quality checks.
4. Open a pull request with a clear summary and validation results.

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE) for details.

## Author

**Samuel Olagbenro**  
Data Scientist | AI/ML Engineer | Generative AI and Agentic AI

- GitHub: [@SamuelOlagbenro](https://github.com/SamuelOlagbenro)
- LinkedIn: [Samuel Olagbenro](https://www.linkedin.com/in/samuel-olagbenro-b27a433a0)

<div align="center">

---

**ForgeCode AI**  
*Building intelligent systems for autonomous software engineering.*

</div>
