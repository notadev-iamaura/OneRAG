# Contributing to OneRAG

Thanks for helping improve OneRAG. This project aims to stay easy to run,
modular, secure, and verifiable for real RAG deployments.

## Start with a real question

- [Report a counterexample](https://github.com/notadev-iamaura/OneRAG/issues/new?template=playground_case.yml) using fictional text. Pair it with a question that should succeed, then [check both results](docs/community.md#english) after the fix.
- [Share a deployment](https://github.com/notadev-iamaura/OneRAG/issues/new?template=adoption.yml) if you have permission to describe it publicly. Listing consent is separate.
- [Reproduce the framework comparison](docs/framework-benchmark.md#english) with the same passages, questions and reader before proposing retrieval changes.

## Before You Start

1. Search existing issues and pull requests to avoid duplicate work.
2. Open an issue first for large behavior changes, new providers, new vector
   stores, security-sensitive changes, or public API changes.
3. Keep pull requests scoped to one clear problem.
4. Do not include real secrets, private documents, customer data, or production
   logs in issues, tests, commits, screenshots, or fixtures.

## Provider and quality proposals

Show one reproducible use case with synthetic inputs, the current result and the proposed result.
Explain the optional installation, model IDs, outbound data, cost and any change in vector dimensions.
Keep new integrations opt-in and cover missing credentials, unavailable packages, provider errors
and unchanged defaults in offline tests. For an example, see the [reader contract tests](tests/unit/api/test_playground.py).
Use [Playground](docs/playground.md) to share a small, redacted regression case.
Separate live checks from mock results. Include consent and migration instructions before reindexing.

Maintainers can label a proposal as ready for review, awaiting reproduction, or out of scope and
record the reason. For small first contributions, try a new counterexample, a translated UI string
or an improvement to the quick start.

## Local Setup

```bash
uv sync
cd frontend && npm ci
```

For backend-only work, `uv sync` is enough. For frontend work, run commands from
the `frontend/` directory unless a script says otherwise.

## Quality Gates

Run the smallest sufficient set for the files you touched:

```bash
make lint
make type-check
make lint-imports
ENVIRONMENT=test uv run pytest --tb=short -q --timeout=60 --ignore=tests/integration
```

```bash
cd frontend
npm run warning-gate:self-test
npm run build:warning-gate
npm run lint
npm run test:warning-gate
```

Docker, quickstart, and integration changes should also include the relevant
compose or smoke-test evidence in the pull request.

Operational-readiness changes should normally include:

```bash
make test-operational-smoke
```

This target checks the current readiness/startup contracts, compose
healthchecks, quickstart data safety, and entrypoint shell syntax.

## Architecture Expectations

- Use the existing dependency-injection providers and factories.
- Keep LLM calls behind the configured LLM factory.
- Register vector database changes through the vector store and retriever
  factories.
- Use structured `ErrorCode` based errors for new backend error paths.
- Add observability fields through the existing metrics models when adding new
  runtime metrics.
- Do not add `TODO` or `FIXME` comments. Resolve the issue or open a tracked
  follow-up.

## Pull Request Checklist

Before opening a PR:

- Rebase or branch from the latest `main`.
- Include a concise summary of user-visible behavior.
- List commands run and their results.
- Call out skipped checks and why they were skipped.
- Include screenshots or API examples for user-facing UI/API changes.
- Note security, privacy, migration, or compatibility impact when relevant.

Maintainers may ask for smaller PRs when a change mixes unrelated behavior,
refactors, and documentation.
