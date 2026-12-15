# ForgeCode AI

### An Autonomous AI Software Engineering Agent

ForgeCode AI is an open-source AI engineering project focused on building an autonomous coding agent powered by fine-tuned open-source language models, agentic workflows and repository intelligence.

The goal is to create an intelligent software engineering assistant capable of understanding codebases, planning implementations, generating code, debugging errors, reviewing changes and automating software development workflows.

**Project Status: Active Development**


## Tech Stack

### Core Engineering

![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![Pydantic](https://img.shields.io/badge/Pydantic-E92063?style=for-the-badge&logo=pydantic&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-1C3C3C?style=for-the-badge&logo=langchain&logoColor=white)

### Machine Learning & Model Training

![PyTorch](https://img.shields.io/badge/PyTorch-EE4C2C?style=for-the-badge&logo=pytorch&logoColor=white)
![Hugging Face](https://img.shields.io/badge/Hugging%20Face-FFD21E?style=for-the-badge&logo=huggingface&logoColor=black)
![PEFT](https://img.shields.io/badge/PEFT-FF9D00?style=for-the-badge)
![QLoRA](https://img.shields.io/badge/QLoRA-7B42BC?style=for-the-badge)
![Google Colab](https://img.shields.io/badge/Google%20Colab-F9AB00?style=for-the-badge&logo=googlecolab&logoColor=black)

### Development & Quality Engineering

![Pytest](https://img.shields.io/badge/Pytest-0A9EDC?style=for-the-badge&logo=pytest&logoColor=white)
![Ruff](https://img.shields.io/badge/Ruff-D7FF64?style=for-the-badge&logo=ruff&logoColor=black)
![Git](https://img.shields.io/badge/Git-F05032?style=for-the-badge&logo=git&logoColor=white)
![GitHub](https://img.shields.io/badge/GitHub-181717?style=for-the-badge&logo=github&logoColor=white)

### Planned Infrastructure

![Docker](https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white)
![AWS](https://img.shields.io/badge/AWS-232F3E?style=for-the-badge&logo=amazonwebservices&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)
![Redis](https://img.shields.io/badge/Redis-DC382D?style=for-the-badge&logo=redis&logoColor=white)
![Qdrant](https://img.shields.io/badge/Qdrant-DC244C?style=for-the-badge)

## 1. Project Overview

Traditional AI coding assistants primarily focus on responding to individual programming requests.

ForgeCode AI explores a more autonomous approach to software engineering.

Rather than simply generating code snippets, the intended system will coordinate multiple capabilities to work on software engineering tasks.

The long-term objective is to build an agent that can:

- Understand existing software repositories.
- Analyse project architecture and dependencies.
- Plan multi-step engineering tasks.
- Generate and modify code across multiple files.
- Debug implementation errors.
- Generate and execute tests.
- Review code quality and security.
- Maintain task context and execution history.
- Integrate with Git-based development workflows.

---

## 2. Architecture

ForgeCode AI is being designed as a modular AI software engineering system.

```mermaid
flowchart TD
    A[Developer Interface] --> B[FastAPI Backend]

    B --> C[ForgeAgent - LangGraph]

    C --> D[Model Gateway]
    C --> E[Repository Intelligence]
    C --> F[Tool Execution]
    C --> G[Agent Memory]

    D --> H[Fine-Tuned Coding Model]

    E --> I[Codebase Indexing]
    F --> J[Isolated Execution Runtime]

    H --> K[Model Evaluation]
    G --> L[Task Checkpoints]
```

The architecture is a target design. Several components are still under development.

### Core Components

| Component    | Responsibility                        |
| ------------ | ------------------------------------- |
| ForgeModel   | Fine-tuned coding language model      |
| ForgeAgent   | Agent orchestration and task planning |
| ForgeRuntime | Isolated code execution               |
| ForgeMemory  | Repository context and task state     |
| ForgeStudio  | Developer interface                   |

---

## 3. Implementation Progress

### Implemented

- FastAPI application foundation.
- Centralised configuration management using Pydantic Settings.
- Structured JSON logging.
- Custom application exception hierarchy.
- Request ID middleware.
- Application startup and shutdown management.
- Liveness and readiness endpoints.
- Unit and integration testing foundation.
- Python linting and static type-checking configuration.

### Under Development

- Model Gateway and inference abstraction.
- Qwen coding model integration.
- LangGraph agent orchestration.
- Repository indexing and contextual retrieval.
- File management and Git tools.
- Human approval workflows.
- Fine-tuning dataset preparation.
- QLoRA training pipeline.

### Planned

- Autonomous debugging and testing loops.
- Secure sandbox execution.
- Multi-file code modification.
- Code review and security analysis.
- Persistent agent memory.
- Developer workspace interface.
- AWS deployment.
- CI/CD automation and production monitoring.

---

## 4. Model Fine-Tuning Strategy

ForgeCode AI is designed around adapting an open-source coding model rather than training a foundation model from scratch.

### Initial Model

**Qwen2.5-Coder-3B-Instruct**

The initial experimentation strategy is supervised fine-tuning using Quantized Low-Rank Adaptation (QLoRA).

### Training Stack

- PyTorch
- Hugging Face Transformers
- Hugging Face Datasets
- TRL
- PEFT
- BitsAndBytes

### Training Environment

Google Colab will provide the initial GPU training environment.

### Training Objectives

The fine-tuning dataset will focus on:

1. Code generation.
2. Software debugging.
3. Unit test generation.
4. Software architecture.
5. Code review.
6. Secure coding practices.
7. Engineering instruction following.

Model performance will be evaluated against the original base model before claiming improvements.

---

## 5. Getting Started

### Prerequisites

- Python 3.11–3.14
- Git
- Visual Studio Code (recommended)

### Clone the Repository

```bash
git clone https://github.com/SamuelOlagbenro/ForgeCode-AI-.git

cd ForgeCode-AI-
```

### Create a Virtual Environment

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

### Install Development Dependencies

```bash
python -m pip install --upgrade pip

pip install -r requirements-dev.txt
```

### Configure Environment Variables

Copy `.env.example` to `.env`.

```powershell
Copy-Item .env.example .env
```

The environment template contains the application's configuration options.

Do not commit `.env` or actual credentials to GitHub.

### Run the Application

```bash
python -m uvicorn forgecode.api.main:app --reload
```

The API will be available at:

```text
http://127.0.0.1:8000
```

Interactive API documentation:

```text
http://127.0.0.1:8000/docs
```

---

## 6. API Health Endpoints

The initial application exposes health endpoints for monitoring application availability.

| Method | Endpoint        | Description           |
| ------ | --------------- | --------------------- |
| GET    | `/health/live`  | Application liveness  |
| GET    | `/health/ready` | Application readiness |

Example:

```bash
curl http://127.0.0.1:8000/health/live
```

```bash
curl http://127.0.0.1:8000/health/ready
```

---

## 7. Testing & Code Quality

ForgeCode AI uses automated testing and static analysis as part of its development workflow.

### Run Tests

```bash
python -m pytest -v
```

### Run Ruff

```bash
python -m ruff check .
```

### Check Formatting

```bash
python -m ruff format --check .
```

### Static Type Checking

```bash
python -m basedpyright forgecode tests
```

The intention is to maintain reliable, readable, testable and maintainable application code.

---

## 8. Project Structure

```text
ForgeCode-AI-/
│
├── configs/
│
├── data/
│   ├── raw/
│   └── processed/
│
├── notebooks/
│
├── training/
│   ├── prepare_dataset.py
│   ├── train_qlora.py
│   └── evaluate.py
│
├── models/
│   ├── base/
│   └── adapters/
│
├── forgecode/
│   ├── core/
│   │   ├── config.py
│   │   ├── logging.py
│   │   ├── exceptions.py
│   │   └── health.py
│   │
│   ├── models/
│   │
│   ├── agent/
│   │
│   ├── tools/
│   │
│   ├── runtime/
│   │
│   ├── memory/
│   │
│   └── api/
│       ├── main.py
│       ├── health.py
│       ├── schemas.py
│       └── dependencies.py
│
├── tests/
│   ├── unit/
│   └── integration/
│
├── scripts/
│
├── docs/
│
├── .env.example
├── .gitignore
├── pyproject.toml
├── requirements-dev.txt
└── requirements-colab.txt
```

---

## 9. Engineering Principles

ForgeCode AI is being developed with the following engineering principles:

- Modular and maintainable architecture.
- Separation of business logic and infrastructure.
- Type-safe Python development.
- Automated testing and quality checks.
- Explicit error handling and observability.
- Reproducible machine learning experiments.
- Secure execution of generated code.
- Human oversight for sensitive operations.
- Model-independent agent architecture.

---

## 10. Security Considerations

Executing AI-generated code introduces security risks.

The project intends to use isolated execution environments, workspace restrictions, execution limits and approval mechanisms.

Generated code must not automatically receive unrestricted access to the host operating system, credentials or network resources.

ForgeCode AI is an experimental project and is not currently intended for unrestricted production execution.

---

## 11. Roadmap

| Phase | Objective                       | Status      |
| ----- | ------------------------------- | ----------- |
| 1     | Project foundation              | Completed   |
| 2     | Core application infrastructure | Completed   |
| 3     | Model Gateway                   | Implemented |
| 4     | QLoRA fine-tuning               | In Progress |
| 5     | LangGraph agent                 | Planned     |
| 6     | Repository intelligence         | Planned     |
| 7     | Secure execution runtime        | Planned     |
| 8     | Developer interface             | Planned     |
| 9     | AWS deployment                  | Planned     |
| 10    | Evaluation and observability    | Planned     |

---

## 12. Contributing

Contributions, ideas and constructive feedback are welcome.

For substantial changes:

1. Create a feature branch.
2. Implement the changes.
3. Add or update tests.
4. Run the project's quality checks.
5. Open a pull request describing the changes.

---

## 13. License

This project is licensed under the MIT License.

See [LICENSE](LICENSE) for details.


## Author

**Samuel Olagbenro**

Data Scientist | AI/ML Engineer | GenAI & Agentic AI Engineer

GitHub: [@SamuelOlagbenro](https://github.com/SamuelOlagbenro)

LinkedIn: [Samuel Olagbenro](https://www.linkedin.com/in/samuel-olagbenro-b27a433a0)


\<p align="center">
&#x20; \<strong>ForgeCode AI\</strong>\<br/>
&#x20; Building intelligent systems for autonomous software engineering.
\</p>
