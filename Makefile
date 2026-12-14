.PHONY: help install install-dev sync update run dev test test-operational-smoke lint format clean docker-build docker-run neo4j-up neo4j-down neo4j-logs test-neo4j start start-down start-logs start-load frontend-install frontend-dev frontend-build frontend-lint frontend-test frontend-warning-gate-self-test start-full start-full-down start-full-logs start-full-build easy-start easy-start-load easy-start-chat easy-start-clean

# 기본 타겟
.DEFAULT_GOAL := help

# 도움말
help:
	@echo "OneRAG - Makefile Commands"
	@echo "================================="
	@echo ""
	@echo "🚀 Start (처음 시작하세요!):"
	@echo "  start           - 원클릭 실행 (Docker: Weaviate + API + 샘플데이터)"
	@echo "  start-down      - 서비스 종료"
	@echo "  start-logs      - 로그 확인"
	@echo "  start-load      - 샘플 데이터만 로드"
	@echo ""
	@echo "📦 설치:"
	@echo "  install         - uv로 프로덕션 의존성 설치"
	@echo "  install-dev     - uv로 개발 의존성 포함 설치"
	@echo "  sync            - uv.lock 파일과 동기화"
	@echo "  update          - 의존성 업데이트"
	@echo ""
	@echo "🔧 개발:"
	@echo "  run             - 프로덕션 서버 실행"
	@echo "  dev             - 개발 서버 실행"
	@echo "  dev-reload      - 개발 서버 (자동 리로드)"
	@echo "  dev-fast        - 빠른 개발 서버 (로깅 최소화)"
	@echo ""
	@echo "🧪 테스트:"
	@echo "  test            - 테스트 실행"
	@echo "  test-operational-smoke - 운영 안정성 smoke 테스트"
	@echo "  test-cov        - 테스트 커버리지"
	@echo "  test-eval       - 평가 테스트 (CI/CD 품질 게이트)"
	@echo "  eval            - 외부 호출 없이 샘플 문항으로 구성 비교"
	@echo "  benchmark-ko    - 한국어 합성 문항으로 검색 회귀 점검"
	@echo "  eval-internal   - OpenRouter 기반 답변 평가"
	@echo "  playground      - 로컬 비교 화면 실행 (http://127.0.0.1:5017)"
	@echo ""
	@echo "✨ 코드 품질:"
	@echo "  lint            - 코드 린팅 (ruff)"
	@echo "  lint-fix        - 린팅 자동 수정"
	@echo "  lint-imports    - 의존성 계층 검증"
	@echo "  format          - 코드 포맷팅"
	@echo "  type-check      - 타입 체크 (mypy)"
	@echo ""
	@echo "🐳 Docker:"
	@echo "  docker-build    - Docker 이미지 빌드"
	@echo "  docker-run      - Docker 컨테이너 실행"
	@echo ""
	@echo "📊 Neo4j (GraphRAG):"
	@echo "  neo4j-up        - Neo4j 컨테이너 시작"
	@echo "  neo4j-down      - Neo4j 컨테이너 종료"
	@echo "  neo4j-logs      - Neo4j 로그 확인"
	@echo "  test-neo4j      - Neo4j 통합 테스트"
	@echo ""
	@echo "🎨 Frontend (React):"
	@echo "  frontend-install - 프론트엔드 의존성 설치"
	@echo "  frontend-dev     - 프론트엔드 개발 서버 (localhost:5000)"
	@echo "  frontend-build   - 프론트엔드 warning-gated 프로덕션 빌드"
	@echo "  frontend-lint    - 프론트엔드 린트 검사"
	@echo "  frontend-test    - 프론트엔드 warning-gated 테스트"
	@echo "  frontend-warning-gate-self-test - 프론트엔드 warning gate 자체 검증"
	@echo ""
	@echo "🏠 Easy Start (Docker 불필요! 비개발자 추천):"
	@echo "  easy-start            - Docker 없이 간편 실행 (ChromaDB + BM25)"
	@echo "  easy-start-load       - ChromaDB 샘플 데이터 로드"
	@echo "  easy-start-chat       - CLI 챗봇 실행"
	@echo "  easy-start-clean      - 간편 시작 데이터 삭제"
	@echo ""
	@echo "🔗 Start Full (Frontend + Backend + Weaviate):"
	@echo "  start-full      - 전체 스택 Docker Compose 실행"
	@echo "  start-full-down - 서비스 종료"
	@echo "  start-full-logs - 로그 확인"
	@echo "  start-full-build - Docker 이미지 빌드"

# uv 설치 확인
check-uv:
	@command -v uv >/dev/null 2>&1 || { echo "uv가 설치되어 있지 않습니다. 'curl -LsSf https://astral.sh/uv/install.sh | sh'로 설치하세요."; exit 1; }

# 프로덕션 의존성 설치
install: check-uv
	uv sync --no-dev

# 개발 의존성 포함 설치
install-dev: check-uv
	uv sync

# lock 파일과 동기화
sync: check-uv
	uv sync

# 의존성 업데이트
update: check-uv
	uv lock --upgrade

# 프로덕션 서버 실행
run: install
	uv run python main.py

# 개발 서버 실행
dev: install-dev
	uv run python main.py

# 개발 서버 실행 (uvicorn 직접 실행)
dev-reload: install-dev
	uv run uvicorn main:app --reload --host 0.0.0.0 --port 8001 --reload-delay 0.25

# 빠른 개발 서버 (로깅 최소화)
dev-fast: install-dev
	uv run uvicorn main:app --reload --host 0.0.0.0 --port 8001 --log-level warning --reload-delay 0.25

# 테스트 실행 (UV 환경)
# 기본 테스트: live(실네트워크/유료 API/외부 서비스) 테스트는 제외한다.
test: install-dev
	ENVIRONMENT=test uv run pytest -m "not live"

# live 테스트: 실제 외부 서비스/유료 API 호출. ONERAG_RUN_LIVE_PROVIDER_TESTS=1 이 필요하다.
test-live: install-dev
	ENVIRONMENT=test ONERAG_RUN_LIVE_PROVIDER_TESTS=1 uv run pytest -m live

# 테스트 실행 (시스템 Python 환경 - UV 문제 시 대안)
test-system:
	@echo "🐍 Using system Python environment..."
	@if [ ! -d ".venv_system" ]; then \
		echo "Creating system Python environment..."; \
		python3 -m venv .venv_system; \
		.venv_system/bin/pip install pytest pytest-asyncio fastapi pyyaml structlog psutil; \
	fi
	@source .venv_system/bin/activate && python -m pytest

# 테스트 환경 자동 설정 및 실행
test-auto:
	@echo "🚀 Auto-configuring test environment..."
	@./scripts/test-env-setup.sh --minimal
	@if [ -d ".venv" ] && [ -f ".venv/bin/activate" ]; then \
		echo "Using UV environment..."; \
		source .venv/bin/activate && python -m pytest; \
	elif [ -d ".venv_system" ]; then \
		echo "Using system Python environment..."; \
		source .venv_system/bin/activate && python -m pytest; \
	else \
		echo "❌ No suitable environment found"; \
		exit 1; \
	fi

# 기본 테스트 (타임아웃 방지)
# 가장 빠른 기본 점검: 앱 기동 가드 + readiness 계약 (예전 tests/test_basic.py 등은 삭제됨)
test-basic: install-dev
	@echo "🧪 Running basic tests only..."
	ENVIRONMENT=test uv run pytest tests/test_main_startup.py tests/unit/api/test_health_readiness.py -v --tb=short

# 테스트 커버리지
# pyproject addopts가 pytest_cov 플러그인을 끄므로(-p no:pytest_cov) 여기서 명시적으로 켠다.
test-cov: install-dev
	ENVIRONMENT=test uv run pytest -p pytest_cov --cov=app --cov-report=html --cov-report=term -m "not live"

# 운영 안정성 smoke 테스트 (CI와 로컬에서 동일하게 사용)
test-operational-smoke:
	ENVIRONMENT=test uv run pytest \
		tests/unit/api/test_health_readiness.py \
		tests/unit/lib/test_startup_policy.py \
		tests/unit/lib/test_env_validator.py \
		tests/unit/core/test_di_container_startup_policy.py \
		tests/unit/test_compose_healthcheck_contract.py \
		tests/unit/quickstart/test_load_sample_data.py \
		tests/unit/easy_start/test_load_data.py \
		tests/test_main_startup.py \
		tests/lib/test_environment.py \
		-q --tb=short --timeout=60
	docker compose config --quiet
	docker compose --profile fullstack config --quiet
	WEAVIATE_API_KEY=dummy FASTAPI_AUTH_KEY=dummy VITE_API_BASE_URL=http://localhost:8000 VITE_WS_BASE_URL=ws://localhost:8000 VITE_ACCESS_CODE=dummy docker compose -f docker-compose.prod.yml config --quiet
	sh -n docker-entrypoint.sh
	sh -n frontend/entrypoint.sh

# 통합 검증 (외부 서비스 Weaviate+PostgreSQL + optional provider 포함)
# 정적 게이트(lint/mypy/test)를 넘어 실제 서비스 연결로 integration 테스트를 실행한다.
# 전제: Docker 실행 중, 그리고 아래 선택 의존성 설치:
#   uv sync --extra dev --extra local-embedding
#   uv pip install "https://github.com/explosion/spacy-models/releases/download/ko_core_news_sm-3.7.0/ko_core_news_sm-3.7.0-py3-none-any.whl"
# 상세: docs/INTEGRATION_VERIFICATION.md
verify-integration:
	./scripts/verify-integration.sh

# 평가 테스트 (CI/CD 품질 게이트)
test-eval: install-dev
	uv run pytest -m eval -v

# 문서와 질문을 고정한 로컬 비교. 서버 및 외부 모델 호출 없음.
.PHONY: eval eval-internal playground benchmark-ko
eval: check-uv
	uv run python -m scripts.playground_eval $(EVAL_ARGS)

benchmark-ko: check-uv
	uv run python -m scripts.playground_korean $(EVAL_ARGS)

playground: check-uv
	cd frontend && npm ci && npm run build
	uv run python -m scripts.playground_server

eval-internal: install-dev
	uv run python scripts/run_eval.py

.PHONY: rag-quality-smoke rag-quality-local
RAG_PYTHON ?= uv run python

rag-quality-smoke:
	ENVIRONMENT=test $(RAG_PYTHON) -m pytest -q --tb=short tests/unit/scripts tests/unit/agent/test_synthesizer.py

rag-quality-local:
	@test -n "$(PANELS)" && test -n "$(RUN_DIR)" && test -n "$(MODEL_FILE)" || { echo "Set PANELS, RUN_DIR and MODEL_FILE for the local evaluation." >&2; exit 2; }
	$(RAG_PYTHON) scripts/rag_growth_round.py --panels "$(PANELS)" --output-dir "$(RUN_DIR)" --model-file "$(MODEL_FILE)" --port "$(or $(PORT),18759)" --propose

# 배치 평가 (Ragas 사용)
eval-ragas: install-dev
	uv run python scripts/run_eval.py --provider ragas

# 테스트 환경 진단
test-env-check:
	@echo "🔍 Testing environment diagnosis..."
	@./scripts/test-env-setup.sh --verbose

# 린팅
lint: install-dev
	uv run ruff check .

# 린팅 수정
lint-fix: install-dev
	uv run ruff check --fix .

# 코드 포맷팅
format: install-dev
	uv run black .
	uv run ruff check --fix .

# 타입 체크
type-check: install-dev
	uv run mypy .

# Import 의존성 검증 (v3.1.0+)
lint-imports: install-dev
	@echo "🔍 Checking import dependencies..."
	uv run lint-imports

# 런타임 의존성 취약점 감사 (pip-audit)
# uv 가상환경에는 ensurepip가 없어 pip-audit가 임시 venv를 만들지 못하므로,
# lock을 requirements로 export한 뒤 --no-deps로 고정 버전만 검사한다.
# (python3는 ensurepip가 포함된 시스템/pyenv 인터프리터여야 한다.)
.PHONY: audit
audit:
	@echo "🔎 Auditing runtime dependencies with pip-audit..."
	uv export --frozen --no-dev --no-emit-project --format requirements.txt --no-hashes --output-file .pip-audit-requirements.txt
	@uvx --python python3 pip-audit -r .pip-audit-requirements.txt --no-deps --desc=off; status=$$?; rm -f .pip-audit-requirements.txt; exit $$status

repair-venv-scripts: check-uv
	@echo "🔧 Reinstalling console scripts for moved workspaces..."
	uv sync --reinstall-package import-linter --reinstall-package mypy --reinstall-package pytest

# 의존성 그래프 생성 (v3.1.0+)
deps-graph: install-dev
	@echo "📊 Generating dependency graph..."
	@mkdir -p docs/diagrams
	uv run pydeps app --max-bacon=2 --cluster --rankdir=TB -o docs/diagrams/dependencies.svg
	@echo "✅ Dependency graph saved to docs/diagrams/dependencies.svg"

# 정리
clean:
	find . -type d -name "__pycache__" -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete
	find . -type f -name "*.pyo" -delete
	find . -type f -name "*.log" -delete
	find . -type d -name ".pytest_cache" -exec rm -rf {} +
	find . -type d -name ".mypy_cache" -exec rm -rf {} +
	find . -type d -name ".ruff_cache" -exec rm -rf {} +
	find . -type f -name ".coverage" -delete
	find . -type d -name "htmlcov" -exec rm -rf {} +
	rm -rf uploads/temp/*

# Docker 빌드
docker-build:
	docker build -t rag-chatbot:latest .

# Docker 실행
docker-run:
	docker run -p 8000:8000 --env-file ../.env rag-chatbot:latest

# 환경 정보 출력
info: check-uv
	@echo "Python version:"
	@uv run python --version
	@echo "\nInstalled packages:"
	@uv pip list

# 개발 환경 초기 설정
setup: check-uv
	uv venv
	uv sync
	@echo "\n✅ 개발 환경 설정 완료!"
	@echo "다음 명령어로 개발 서버를 실행하세요: make dev"

# =============================================================================
# Neo4j 관련 명령 (GraphRAG 로컬 개발용)
# =============================================================================

# Neo4j 로컬 시작
neo4j-up:
	docker-compose -f docker-compose.neo4j.yml up -d
	@echo "✅ Neo4j 시작됨"
	@echo "Neo4j UI: http://localhost:7474"
	@echo "Bolt: bolt://localhost:7687"
	@echo "초기 인증: neo4j / testpassword123"

# Neo4j 로컬 중지
neo4j-down:
	docker-compose -f docker-compose.neo4j.yml down
	@echo "✅ Neo4j 중지됨"

# Neo4j 로그 확인
neo4j-logs:
	docker-compose -f docker-compose.neo4j.yml logs -f

# Neo4j 통합 테스트 (로컬 Neo4j 필요)
test-neo4j:
	@echo "🧪 Neo4j 통합 테스트 실행..."
	@echo "⚠️  먼저 'make neo4j-up'으로 Neo4j를 시작하세요"
	NEO4J_URI=bolt://localhost:7687 \
	NEO4J_USER=neo4j \
	NEO4J_PASSWORD=testpassword123 \
	uv run pytest tests/integration/test_neo4j_integration.py -v -m integration

# =============================================================================
# Start 명령 (Docker 원클릭 실행)
# =============================================================================

# .env 파일 확인
check-env:
	@if [ ! -f .env ]; then \
		echo "❌ .env 파일이 없습니다."; \
		echo ""; \
		echo "다음 명령어로 .env 파일을 생성하세요:"; \
		echo "  cp quickstart/.env.quickstart .env"; \
		echo ""; \
		echo "그 후 .env 파일을 열어 API 키를 설정하세요:"; \
		echo "  - Google AI Studio (무료): https://aistudio.google.com/apikey"; \
		echo "  - OpenAI: https://platform.openai.com/api-keys"; \
		exit 1; \
	fi

# Docker 원클릭 실행
start: check-env
	@echo "🚀 OneRAG 시작..."
	@echo ""
	@echo "1️⃣  Docker 서비스 시작 중..."
	docker compose up -d
	@echo ""
	@echo "2️⃣  서비스 준비 대기 중..."
	@sleep 5
	@echo ""
	@echo "3️⃣  샘플 데이터 로드 중..."
	uv run python quickstart/load_sample_data.py
	@echo ""
	@echo "=============================================="
	@echo "🎉 시작 완료!"
	@echo ""
	@echo "📖 API 문서: http://localhost:8000/docs"
	@echo "❤️  Health:   http://localhost:8000/health"
	@echo ""
	@echo "종료: make start-down"
	@echo "=============================================="

# 서비스 종료
start-down:
	@echo "🛑 서비스 종료 중..."
	docker compose down
	@echo "✅ 종료 완료"

# 로그 확인
start-logs:
	docker compose logs -f

# 샘플 데이터만 로드
start-load:
	@echo "📥 샘플 데이터 로드 중..."
	uv run python quickstart/load_sample_data.py

# =============================================================================
# Easy Start 명령 (Docker 불필요, 간편 실행)
# 다국어 지원: make easy-start LANG=en (ko, en, ja, zh)
# =============================================================================

# Docker 없이 간편 실행 (LANG 파라미터로 언어 선택)
easy-start: check-uv
	@echo "🚀 Easy Start — Docker 없이 간편 실행..."
	EASY_START_LANG=$(LANG) uv run --extra local-embedding python easy_start/run.py

# 간편 시작 데이터만 로드
easy-start-load: check-uv
	@echo "📥 ChromaDB 샘플 데이터 로드 중..."
	EASY_START_LANG=$(LANG) uv run --extra local-embedding python easy_start/load_data.py

# 간편 시작 CLI 챗봇만 실행
easy-start-chat: check-uv
	@echo "💬 CLI 챗봇 실행..."
	EASY_START_LANG=$(LANG) uv run --extra local-embedding python easy_start/chat.py

# 간편 시작 데이터 초기화
easy-start-clean:
	@echo "🗑️  간편 시작 데이터 삭제 중..."
	rm -rf easy_start/.chroma_data
	rm -f easy_start/.bm25_index.pkl
	@echo "✅ 초기화 완료"

# =============================================================================
# Frontend 명령 (React 프론트엔드)
# =============================================================================

# 프론트엔드 의존성 설치
frontend-install:
	@echo "📦 프론트엔드 의존성 설치 중..."
	cd frontend && npm ci
	@echo "✅ 프론트엔드 의존성 설치 완료"

# 프론트엔드 개발 서버
frontend-dev: frontend-install
	@echo "🎨 프론트엔드 개발 서버 시작..."
	@echo "URL: http://localhost:5000/playground"
	cd frontend && npm run dev

# 프론트엔드 프로덕션 빌드
frontend-build: frontend-install
	@echo "🔨 프론트엔드 warning-gated 프로덕션 빌드 중..."
	cd frontend && npm run build:warning-gate
	@echo "✅ 프론트엔드 빌드 완료 (frontend/dist/)"

# 프론트엔드 린트
frontend-lint: frontend-install
	@echo "🔍 프론트엔드 린트 검사 중..."
	cd frontend && npm run lint

# 프론트엔드 테스트
frontend-test: frontend-install
	@echo "🧪 프론트엔드 warning-gated 테스트 실행..."
	cd frontend && npm run test:warning-gate

# 프론트엔드 warning gate 자체 검증
frontend-warning-gate-self-test: frontend-install
	@echo "🧪 프론트엔드 warning gate 자체 검증..."
	cd frontend && npm run warning-gate:self-test

# =============================================================================
# Start Full 명령 (Frontend + Backend + Weaviate)
# =============================================================================

# 전체 스택 Docker Compose 실행 (Frontend + Backend + DB + 가이드 챗봇 데이터)
start-full: check-env
	@echo "🚀 전체 스택 서비스 시작 중..."
	@echo ""
	@echo "서비스 목록:"
	@echo "  - Weaviate (벡터 DB): http://localhost:8080"
	@echo "  - Backend (API):      http://localhost:8000"
	@echo "  - Frontend (React):   http://localhost:5173"
	@echo ""
	@echo "1️⃣  Docker 서비스 시작 중..."
	docker compose --profile fullstack up -d
	@echo ""
	@echo "2️⃣  서비스 준비 대기 중..."
	@sleep 10
	@echo ""
	@echo "3️⃣  가이드 챗봇 데이터 로드 중..."
	uv run python quickstart/load_sample_data.py
	@echo ""
	@echo "=============================================="
	@echo "🎉 전체 스택 서비스 준비 완료!"
	@echo ""
	@echo "🎨 Frontend: http://localhost:5173"
	@echo "📖 API Docs: http://localhost:8000/docs"
	@echo "❤️  Health:   http://localhost:8000/health"
	@echo ""
	@echo "💬 가이드 챗봇 테스트 질문:"
	@echo "   - OneRAG 어떻게 설치해?"
	@echo "   - 채팅 API 사용법 알려줘"
	@echo "   - 환경변수 뭐 설정해야 돼?"
	@echo ""
	@echo "종료: make start-full-down"
	@echo "=============================================="

# 전체 스택 서비스 종료
start-full-down:
	@echo "🛑 전체 스택 서비스 종료 중..."
	docker compose --profile fullstack down
	@echo "✅ 종료 완료"

# 전체 스택 로그 확인
start-full-logs:
	docker compose --profile fullstack logs -f

# 전체 스택 Docker 이미지 빌드
start-full-build:
	@echo "🔨 전체 스택 Docker 이미지 빌드 중..."
	docker compose --profile fullstack build
	@echo "✅ 이미지 빌드 완료"
