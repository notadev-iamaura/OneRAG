"""
OneRAG FastAPI Application
한국어 RAG 시스템의 메인 애플리케이션
"""

import asyncio
import inspect
import os
import sys
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, cast

# ⚠️ 중요: 환경 변수를 가장 먼저 로드 (다른 모든 import보다 먼저!)
from dotenv import load_dotenv

# 절대 경로로 .env 파일 명시적 로드
env_path = Path(__file__).parent / ".env"
if env_path.exists():
    load_dotenv(dotenv_path=env_path)
else:
    print(f"⚠️ .env 파일을 찾을 수 없습니다: {env_path}")

# LangSmith 트레이싱 import
try:
    from langchain_core.tracers.langchain import wait_for_all_tracers

    LANGSMITH_AVAILABLE = True
except ImportError:
    LANGSMITH_AVAILABLE = False

import uvicorn
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app import __version__ as APP_VERSION

# Add app directory to path
app_dir = Path(__file__).parent / "app"
sys.path.append(str(app_dir))

# TASK-H3: DI Container import
from app.api import (
    admin,
    analytics,
    chat,
    documents,
    evaluations,  # 평가 API 추가
    health,
    image_chat,  # 이미지 채팅 API 추가 (멀티모달)
    ingest,  # Phase 8: 데이터 적재 API
    langsmith_logs,
    monitoring,  # 모니터링 API 추가
    prompts,
    upload,
)
from app.api.playground import configure as configure_playground
from app.api.playground import router as playground_router
from app.api.routers import (
    admin_eval_router,  # 관리자 평가 API 라우터
    empty_state_router,  # 빈 화면(Empty State) 설정 라우터
    set_admin_config,  # 관리자 라우터 설정 주입
    set_session_module,  # ✅ Task 5: 세션 모듈 주입
    tools_router,  # Tool Use API 라우터
    weaviate_admin_router,  # Weaviate 관리 API 라우터
    websocket_router,  # ✅ Task 4: WebSocket 채팅 라우터
)
from app.api.routers.openai_compat_router import router as openai_compat_router
from app.api.routers.openai_compat_router import set_modules as set_openai_modules

# from app.batch.scheduler import BatchScheduler  # Moved to legacy
from app.core.di_container import (
    AppContainer,
    cleanup_resources,
    initialize_async_resources,
    initialize_async_resources_graceful,  # Graceful Degradation 지원
)
from app.infrastructure.persistence.connection import db_manager  # PostgreSQL 연결 관리자
from app.infrastructure.storage.chat.empty_state_settings_store import (
    ChatEmptyStateSettingsStore,  # 빈 화면 설정 서버 영속화 스토어
)
from app.lib.auth import get_api_key_auth  # API Key 인증
from app.lib.config_loader import ConfigLoader
from app.lib.env_validator import EnvValidator, validate_all_env, validate_provider_env
from app.lib.environment import is_production_environment
from app.lib.logger import get_logger
from app.modules.core.retrieval.rerankers.mode import (
    RerankerModeConfigError,
    preflight_rerank_mode,
)

# Phase 1.3: 신규 Retrieval Architecture (Orchestrator Pattern)

logger = get_logger(__name__)

# DI wiring 대상 패키지 목록 (패키지 단위 자동 wiring)
# 신규 라우터가 Provide[]/@inject 를 써도 자동 wiring — 수동 모듈 열거 금지.
# 과거 wire(modules=[...]) 수동 열거 방식에서 app.api.ingest 가 누락되어
# 엔드포인트가 raw Provide 마커를 주입받아 프로덕션 500 을 낸 결함이 있었다.
# 완전성은 tests/unit/architecture/test_wiring_completeness.py 가 검증한다.
WIRED_PACKAGES: list[str] = ["app.api"]

# Rate limiter
limiter = Limiter(key_func=get_remote_address)

# get_modules_dict의 awaitable 일괄 해소(eager await) 타임아웃 (초).
# async provider(예: mcp_server, cache)의 생성이 행(hang)에 빠지면 앱 기동이
# 무기한 정지하는 결함을 방지한다 — lazy 시절에는 첫 요청만 영향이었지만
# eager 전환 후에는 기동 전체가 멈추므로 상한이 필수다. 타임아웃 시 어느 키의
# provider가 행인지 명시한 RuntimeError로 전환해 fail-fast를 유지한다.
# 60초: 정상 초기화(모델 로드/외부 연결 포함)에 충분하면서 행을 조기 탐지하는 값.
_MODULE_RESOLVE_TIMEOUT_S: float = 60.0


class RAGChatbotApp:
    """RAG 챗봇 메인 애플리케이션 클래스 (DI Container 기반)"""

    def __init__(self) -> None:
        # TASK-H3: DI Container 기반 아키텍처
        self.container = AppContainer()
        self.config: dict[str, Any] | None = None
        self.app = None

    async def initialize_modules(self) -> None:
        """모듈 초기화 (DI Container 기반)"""
        import time

        try:
            start_time = time.time()
            logger.info("🔧 Initializing modules via DI Container...")

            # Phase 1: Configuration 로드
            logger.info("📋 Loading configuration...")

            # Feature Flag: 신규 모듈화된 Pydantic 스키마 사용 여부
            # 환경 변수 USE_MODULAR_SCHEMA=true로 설정하면 신규 스키마 사용
            use_modular_schema = os.getenv("USE_MODULAR_SCHEMA", "false").lower() == "true"

            # 개발/테스트 환경에서는 config 검증 실패를 빠르게 드러냅니다.
            is_development = not is_production_environment()

            config_loader = ConfigLoader()
            self.config = config_loader.load_config(
                validate=True,
                use_modular_schema=use_modular_schema,
                raise_on_validation_error=is_development,  # 개발 환경에서만 에러 발생
            )

            # Both standard and graceful startup must fail before resource creation.
            preflight_rerank_mode(self.config, os.environ)

            provider_validation_strict = (
                is_production_environment()
                or os.getenv("STRICT_PROVIDER_VALIDATION", "false").lower() == "true"
            )
            provider_validation = validate_provider_env(
                self.config,
                strict=provider_validation_strict,
            )
            if not provider_validation.is_valid:
                missing = ", ".join(provider_validation.missing_vars)
                raise RuntimeError(
                    "Invalid provider/environment configuration. "
                    f"Missing or unsupported settings: {missing}"
                )
            for warning in provider_validation.warnings:
                logger.warning(f"⚠️ {warning}")

            # Container에 설정 주입
            self.container.config.from_dict(self.config)

            # Feature Flag: Graceful Degradation 활성화 여부 체크
            enable_graceful_degradation = (
                os.getenv("ENABLE_GRACEFUL_DEGRADATION", "false").lower() == "true"
            )

            # Phase 2-5: Container의 AsyncIO 리소스 초기화
            if enable_graceful_degradation:
                logger.info("🛡️  Graceful Degradation mode enabled")
                await initialize_async_resources_graceful(self.container)
            else:
                logger.info("📦 Standard initialization mode")
                # (내부적으로 5-phase 패턴 실행: Phase 1 LLM Factory → Phase 3 병렬 → Phase 5 순차)
                await initialize_async_resources(self.container)

            total_time = time.time() - start_time
            logger.info("=" * 60)
            logger.info("✅ All modules initialized successfully via Container")
            logger.info(f"⏱️  Total time: {total_time:.2f}s")
            logger.info("=" * 60)

        except RerankerModeConfigError as e:
            health.set_startup_state(False, "failed", {"error": str(e)})
            # Constructor causes may contain credentials; retain the chain for callers,
            # but never serialize it into startup logs.
            logger.error(f"reranker_mode_config_error: {e}")
            raise
        except Exception as e:
            health.set_startup_state(False, "failed", {"error": str(e)})
            logger.error(f"❌ Module initialization failed: {e}", exc_info=True)
            raise

    async def cleanup_modules(self) -> None:
        """모듈 정리 (DI Container 기반)"""
        try:
            logger.info("🧹 Cleaning up modules via Container...")
            await cleanup_resources(self.container)
            logger.info("✅ Module cleanup completed")
        except Exception as e:
            logger.error(f"❌ Error during cleanup: {e}")

    async def get_modules_dict(self) -> dict[str, Any]:
        """
        라우터 의존성 주입을 위한 모듈 딕셔너리 반환 (async)

        기존 코드 호환성 유지:
        - chat.set_dependencies(rag_app.modules, rag_app.config) 패턴 지원
        - Container providers를 dict 형태로 변환

        ⚠️ dependency-injector async Singleton의 Future 반환 특성:
        비동기 팩토리(예: create_mcp_server_instance, create_cache_instance)에
        의존하는 Singleton은 동기 호출 시 인스턴스 대신 asyncio.Future를
        반환한다(초기화가 완료된 뒤에도 finished Future 그대로). 이를 unwrap
        하지 않고 dict에 담으면 사용 지점에서 truthy Future로 인해
        "'_asyncio.Future' object has no attribute ..." AttributeError가
        발생한다 (예: use_agent=true의 agent_orchestrator.run, /v1의
        retrieval.search). 따라서 반환 직전에 모든 값을 일괄 await로 해소한다.

        Returns:
            모듈 이름 → 모듈 인스턴스 매핑 딕셔너리 (Future/awaitable 미포함)
        """
        # query_expansion은 추상 메서드 미구현으로 인해 optional 처리
        try:
            query_expansion = self.container.query_expansion()
        except TypeError as e:
            logger.warning(f"⚠️ Query expansion provider failed: {e}, using None")
            query_expansion = None

        modules: dict[str, Any] = {
            "llm_factory": self.container.llm_factory(),
            # "ip_geolocation": self.container.ip_geolocation(),  # 비활성화: 세션 생성 타임아웃 원인 (DI 컨테이너에서 제거됨)
            "session": self.container.session(),
            "document_processor": self.container.document_processor(),
            "generation": self.container.generation(),
            "evaluation": self.container.evaluation(),
            # retrieval Factory는 async이므로, 이미 초기화된 Singleton인 retrieval_orchestrator 사용
            # retrieval_orchestrator는 .search() 등 동일한 인터페이스를 제공
            "retrieval": self.container.retrieval_orchestrator(),
            "retrieval_orchestrator": self.container.retrieval_orchestrator(),
            "query_router": self.container.query_router(),
            "query_expansion": query_expansion,
            "self_rag": self.container.self_rag(),
            "circuit_breaker_factory": self.container.circuit_breaker_factory(),  # ✅ Circuit Breaker Factory 추가
            "sql_search_service": self.container.sql_search_service(),  # ✅ SQL Search Service 추가 (Phase 3)
            # Phase 2.5: 비용 추적기/성능 메트릭을 공유 — ChatService와 admin이 동일
            # 컨테이너 싱글톤을 사용해야 실제 비용이 /api/admin에 반영된다.
            "cost_tracker": self.container.cost_tracker(),
            "performance_metrics": self.container.performance_metrics(),
            # Phase 2.6: Grok answer 모드 / Agentic RAG 의존성 — RAGPipeline에 전달돼야
            # grok answer 모드와 use_agent=true가 동작한다.
            "grok_answer_provider": self.container.grok_answer_provider(),
            "agent_orchestrator": self.container.agent_orchestrator(),
        }

        # dependency-injector async Singleton이 반환한 Future/awaitable을 일괄 해소
        # (docstring 참조 — unwrap 누락 시 사용 지점에서 AttributeError P0 결함 발생)
        # 각 await에 타임아웃을 걸어 async provider 행(hang) 시 기동이 무기한
        # 정지하는 것을 방지한다. 실패는 숨기지 않고 어느 키가 행인지 명시한
        # RuntimeError로 전환해 전파한다 (fail-fast 유지 + 진단 가능성 확보).
        for name, value in modules.items():
            if asyncio.isfuture(value) or inspect.isawaitable(value):
                try:
                    modules[name] = await asyncio.wait_for(
                        value, timeout=_MODULE_RESOLVE_TIMEOUT_S
                    )
                except TimeoutError as e:
                    # Python 3.11+: asyncio.TimeoutError == builtins.TimeoutError
                    raise RuntimeError(
                        f"모듈 provider 해소 타임아웃: '{name}' provider가 "
                        f"{_MODULE_RESOLVE_TIMEOUT_S}초 내에 완료되지 않았습니다. "
                        "해당 async provider(생성 팩토리)의 외부 연결/초기화 행 여부를 "
                        "확인하세요. (앱 기동은 의도적으로 실패 처리됩니다)"
                    ) from e

        return modules


# 글로벌 앱 인스턴스
rag_app = RAGChatbotApp()

# Rate Limiter 인스턴스 (전역 생성 - lifespan에서 cleanup task 관리)
from app.middleware.rate_limiter import RateLimiter


def _get_int_env(name: str, default: int, *aliases: str) -> int:
    """Read a positive integer environment variable with alias fallback."""
    selected_name = name
    raw_value = os.getenv(name)
    if raw_value is None:
        for alias in aliases:
            alias_value = os.getenv(alias)
            if alias_value is not None:
                selected_name = alias
                raw_value = alias_value
                break
    if raw_value is None:
        return default
    try:
        value = int(raw_value)
        if value <= 0:
            raise ValueError
        return value
    except ValueError:
        logger.warning(
            "잘못된 정수 환경변수 값, 기본값 사용",
            extra={"name": selected_name, "value": raw_value, "default": default},
        )
        return default


RATE_LIMIT_IP = _get_int_env("ONERAG_RATE_LIMIT_IP_PER_MINUTE", 30, "RATE_LIMIT_IP")
RATE_LIMIT_SESSION = _get_int_env(
    "ONERAG_RATE_LIMIT_SESSION_PER_MINUTE", 10, "RATE_LIMIT_SESSION"
)
RATE_LIMIT_WINDOW_SECONDS = _get_int_env(
    "ONERAG_RATE_LIMIT_WINDOW_SECONDS", 60, "RATE_LIMIT_WINDOW_SECONDS"
)
CHAT_RATE_LIMIT_IP = _get_int_env(
    "ONERAG_CHAT_RATE_LIMIT_IP_PER_MINUTE", 20, "CHAT_RATE_LIMIT_IP"
)
CHAT_RATE_LIMIT_SESSION = _get_int_env(
    "ONERAG_CHAT_RATE_LIMIT_SESSION_PER_MINUTE", 10, "CHAT_RATE_LIMIT_SESSION"
)

rate_limiter = RateLimiter(
    ip_limit=RATE_LIMIT_IP,
    session_limit=RATE_LIMIT_SESSION,
    window_seconds=RATE_LIMIT_WINDOW_SECONDS,
)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """애플리케이션 라이프사이클 관리"""
    # LangSmith 트레이싱 설정
    langsmith_enabled = False

    # 시작 시
    try:
        logger.info("🚀 Starting OneRAG Application...")

        # NOTE: Legacy Batch Crawler startup logic removed (Moved to Ingestion API)
        # See app/api/ingest.py for new usage.

        # 환경 변수 검증 (CRITICAL: 필수 환경 변수 확인)
        logger.info("🔍 환경 변수 검증 시작...")
        validation_result = validate_all_env(strict=False)

        if not validation_result.is_valid:
            missing_vars = validation_result.missing_vars
            help_message = EnvValidator.get_missing_env_help(missing_vars)
            logger.error(f"❌ 필수 환경 변수 누락:\n{help_message}")

            # 필수 환경 변수 없으면 서비스 시작 중단
            if missing_vars:
                raise RuntimeError(
                    f"필수 환경 변수 누락: {', '.join(missing_vars)}\n"
                    "서비스를 시작할 수 없습니다. 환경 변수를 설정해주세요."
                )

        if validation_result.warnings:
            for warning in validation_result.warnings:
                logger.warning(f"⚠️ {warning}")

        logger.info("✅ 환경 변수 검증 완료")

        # 🚨 보안 강화: 프로덕션 환경에서 필수 환경 변수 추가 검증
        from app.lib.environment import validate_required_env_vars

        if is_production_environment():
            logger.info("🔒 프로덕션 환경 감지 - 필수 환경 변수 검증...")
            validate_required_env_vars()  # FASTAPI_AUTH_KEY 등 필수 검증
            logger.info("✅ 프로덕션 필수 환경 변수 검증 완료")

        # PostgreSQL 데이터베이스 초기화 (Railway 배포용)
        try:
            logger.info("🔧 PostgreSQL 연결 초기화 중...")
            await db_manager.initialize()

            logger.info("📦 데이터베이스 테이블 생성 중...")
            await db_manager.create_tables()

            logger.info("✅ PostgreSQL 초기화 완료!")
        except Exception as e:
            logger.warning(f"⚠️ PostgreSQL 초기화 실패 (무시하고 계속): {e}")

        # Weaviate 자동 초기화 (Railway 배포용)
        if os.getenv("WEAVIATE_AUTO_INIT", "false").lower() == "true":
            try:
                logger.info("🔧 Weaviate 자동 초기화 시작...")

                from app.lib.weaviate_setup import create_schema

                # 스키마 생성
                schema_created = await create_schema()

                if schema_created:
                    logger.info("✅ Weaviate 스키마 초기화 완료!")

                    # 데이터 자동 인덱싱 (옵션)
                    if os.getenv("WEAVIATE_AUTO_INDEX", "false").lower() == "true":
                        logger.info("📊 데이터 자동 인덱싱 시작...")

                        from app.modules.ingestion.bulk_index import index_all_data

                        result = await index_all_data()
                        logger.info(
                            f"✅ 데이터 인덱싱 완료: {result['count']}개 문서 ({result['duration']:.2f}초)"
                        )
                else:
                    logger.warning("⚠️ Weaviate 스키마 생성 실패")

            except Exception as e:
                logger.warning(f"⚠️ Weaviate 자동 초기화 실패 (무시하고 계속): {e}")

        # LangSmith 트레이싱 초기화 (환경변수 기반)
        if LANGSMITH_AVAILABLE:
            langsmith_tracing = os.getenv("LANGSMITH_TRACING", "false").lower() == "true"
            langsmith_api_key = os.getenv("LANGSMITH_API_KEY")
            langsmith_project = os.getenv("LANGSMITH_PROJECT", "rag-chatbot")

            if langsmith_tracing and langsmith_api_key:
                # 환경변수를 통해 LangSmith 자동 활성화
                os.environ["LANGCHAIN_TRACING_V2"] = "true"
                os.environ["LANGCHAIN_PROJECT"] = langsmith_project
                langsmith_enabled = True
                logger.info(f"📊 LangSmith tracing enabled for project: {langsmith_project}")
            else:
                logger.info("📊 LangSmith tracing disabled")
        else:
            logger.info("📊 LangSmith not available")

        # 모듈 초기화 (DI Container 기반)
        await rag_app.initialize_modules()

        # Container providers → dict 변환 (라우터 호환성)
        # async Singleton Future 해소를 위해 await 필요 (get_modules_dict docstring 참조)
        modules_dict = await rag_app.get_modules_dict()

        # Config 초기화 검증 (타입 안전성)
        assert rag_app.config is not None, "Config must be initialized before router setup"

        # 라우터에 의존성 주입
        chat.set_dependencies(modules_dict, rag_app.config)
        upload.set_dependencies(modules_dict, rag_app.config)
        documents.set_dependencies(modules_dict, rag_app.config)
        admin.set_dependencies(modules_dict, rag_app.config)
        # Phase 2.2: monitoring/prompts에 공유 컨테이너 주입 (새 AppContainer 생성 방지)
        monitoring.set_container(rag_app.container)
        prompts.set_container(rag_app.container)
        # P2 구조 개선: 패키지 단위 wiring — WIRED_PACKAGES 하위 전 모듈의
        # Provide[]/@inject 마커를 일괄 해소한다 (wire 미호출 시 500).
        # 개별 모듈 수동 열거는 신규 라우터 누락 결함의 재발 경로이므로 금지.
        rag_app.container.wire(packages=WIRED_PACKAGES)
        # Phase 1-3 개선: retrieval 모듈을 health API에 전달
        health.set_retrieval_module(modules_dict["retrieval"])
        health.set_startup_state(True, "ready", {"modules": "initialized"})
        # 평가 라우터 초기화
        evaluations.init_evaluation_router(modules_dict["evaluation"])
        # Admin 평가 라우터에 설정 주입
        set_admin_config(rag_app.config)
        # ✅ Task 5: Admin 라우터에 세션 모듈 주입
        set_session_module(modules_dict["session"])

        # Tool Use 라우터 초기화 (DI Container에서 주입)
        tool_executor = rag_app.container.tool_executor()
        tools_router.set_tool_executor(tool_executor)
        logger.info("✅ ToolExecutor 초기화 및 주입 완료 (DI Container)")

        # ✅ Task 4: WebSocket 라우터에 ChatService 주입
        from app.api.services.chat_service import ChatService

        chat_service_instance = ChatService(modules_dict, rag_app.config)
        websocket_router.set_chat_service(chat_service_instance)
        logger.info("✅ WebSocket 라우터에 ChatService 주입 완료")
        # WebSocket 메시지는 HTTP 미들웨어가 보지 못하므로 같은 한도를 라우터에 직접 주입한다.
        websocket_router.set_rate_limiter(
            rate_limiter,
            ip_limit=CHAT_RATE_LIMIT_IP,
            session_limit=CHAT_RATE_LIMIT_SESSION,
        )

        # OpenAI 호환 API에 모듈 주입
        # chat_service를 주입해야 /v1이 메인 채팅과 동일한 RAG 체인을 재사용하고
        # (rerank·멀티쿼리), messages 배열의 멀티턴 히스토리를 임시 세션으로 적재해
        # standalone-rewrite/anchor가 직전 맥락을 참조한다(미주입 시 retriever 폴백).
        configure_playground(modules_dict.get("llm_factory"), rag_app.config or {})
        set_openai_modules({
            "llm_factory": modules_dict.get("llm_factory"),
            "retrieval": modules_dict.get("retrieval"),
            "chat_service": chat_service_instance,
        })
        logger.info("✅ OpenAI 호환 API 모듈 주입 완료")

        # 빈 화면(Empty State) 설정 스토어 주입 (서버 영속화).
        # DB 미연결 환경에서도 graceful 하게 동작하며(공개 조회는 코드 기본값 폴백),
        # 기존 공유 DatabaseManager 싱글톤을 재사용한다(추가 연결 없음).
        empty_state_db_manager = rag_app.container.database_manager()
        empty_state_router.set_store(
            ChatEmptyStateSettingsStore(db_manager=empty_state_db_manager)
        )
        logger.info("✅ 빈 화면 설정 스토어 주입 완료")

        # Rate Limiter cleanup task 시작 (24시간 주기 메모리 정리)
        rate_limiter.start_cleanup_task()
        logger.info("✅ Rate Limiter cleanup task started")

        logger.info("✅ Application started successfully")

    except Exception as e:
        logger.error(f"❌ Failed to start application: {e}")
        raise

    yield

    # 종료 시
    try:
        # Rate Limiter cleanup task 중지
        await rate_limiter.stop_cleanup_task()
        logger.info("✅ Rate Limiter cleanup task stopped")

        # Tool Executor 리소스 정리 (httpx AsyncClient 종료, DI Container에서)
        try:
            tool_executor = rag_app.container.tool_executor()
            await tool_executor.cleanup()
        except Exception as e:
            logger.warning(f"⚠️ Tool Executor cleanup warning: {e}")

        await rag_app.cleanup_modules()

        # PostgreSQL 연결 종료 (안전하게 처리)
        try:
            if db_manager._initialized:
                await db_manager.close()
        except Exception as e:
            logger.warning(f"⚠️ PostgreSQL close warning: {e}")

        # Weaviate 연결 종료 (이슈 #2 수정: 싱글톤 명시적 종료)
        try:
            from app.lib.weaviate_client import close_weaviate_client

            close_weaviate_client()
            logger.info("✅ Weaviate client closed")
        except Exception as e:
            logger.warning(f"⚠️ Weaviate close warning: {e}")

        # MongoDB 연결 종료 (이슈 #5 수정: 싱글톤 명시적 종료)
        try:
            from app.lib.mongodb_client import mongodb_client
            mongodb_client.close()
            logger.info("✅ MongoDB client closed")
        except Exception as e:
            logger.warning(f"⚠️ MongoDB close warning: {e}")

        # LangSmith 트레이스 flush
        if langsmith_enabled and LANGSMITH_AVAILABLE:
            try:
                logger.info("📊 Flushing LangSmith traces...")
                wait_for_all_tracers()
                logger.info("📊 LangSmith tracing shutdown completed")
            except Exception as e:
                logger.warning(f"⚠️ LangSmith shutdown error: {e}")

        # Langfuse 트레이스 flush (그레이스풀 종료 시 버퍼에 남은 trace/score 유실 방지)
        # @observe 데코레이터는 전역 langfuse_context를 사용하므로 그 전역을 flush한다.
        # 비활성 시 langfuse_context는 더미(flush=no-op)라 항상 안전하게 호출 가능하다.
        try:
            from app.lib.langfuse_client import langfuse_context

            logger.info("📊 Flushing Langfuse traces...")
            langfuse_context.flush()
            logger.info("📊 Langfuse tracing shutdown completed")
        except Exception as e:
            logger.warning(f"⚠️ Langfuse shutdown error: {e}")

        logger.info("📡 Application shutdown completed")

    except Exception as e:
        logger.error(f"❌ Error during shutdown: {e}")


# FastAPI 앱 생성
app = FastAPI(
    title="OneRAG API",
    description="OneRAG 시스템 - API Key 인증 필요",
    version=APP_VERSION,
    lifespan=lifespan,
)

# Swagger UI에 API Key 인증 추가 (Authorize 버튼)
api_key_auth = get_api_key_auth()
custom_openapi = api_key_auth.get_custom_openapi_func(app)
app.openapi = custom_openapi

# Rate limiting 설정
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# 통합 에러 핸들러 설정
from fastapi.responses import JSONResponse

from app.lib.errors import (
    ErrorCode,
    RAGException,
    format_error_response,
    wrap_exception,
)


def _get_language_from_request(request: Request) -> str:
    """Accept-Language 헤더에서 언어 코드 추출.

    Args:
        request: FastAPI Request 객체

    Returns:
        언어 코드 ("ko" 또는 "en")
    """
    accept_language = request.headers.get("Accept-Language", "ko")

    # "en-US,en;q=0.9,ko;q=0.8" 형식 파싱
    if "en" in accept_language.lower().split(",")[0]:
        return "en"
    return "ko"


@app.exception_handler(RAGException)
async def rag_exception_handler(request: Request, exc: RAGException) -> JSONResponse:
    """RAGException 통합 핸들러 (양언어 지원).

    Features:
    - Accept-Language 헤더 기반 자동 언어 감지
    - 에러 코드별 현지화된 메시지
    - DEBUG 모드에서 기술적 세부사항 노출
    - 해결 방법 제공
    """
    # Accept-Language 헤더에서 언어 감지
    lang = _get_language_from_request(request)

    # 에러 코드 추출 (문자열 또는 Enum)
    error_code = exc.error_code if isinstance(exc.error_code, str) else exc.error_code.value

    # 양언어 에러 응답 생성
    error_response = format_error_response(
        error_code,
        lang=lang,
        include_solutions=True,
        **exc.context,
    )

    # 기본 응답 구조
    response_content: dict[str, Any] = {
        "error": True,
        "error_code": error_response["error_code"],
        "message": error_response["message"],
        "solutions": error_response.get("solutions", []),
    }

    # DEBUG 모드에서만 기술적 세부사항 추가
    debug_mode = os.getenv("DEBUG", "False").lower() == "true"
    if debug_mode:
        response_content["detail"] = str(exc)
        response_content["context"] = exc.context

    return JSONResponse(
        status_code=500,
        content=response_content,
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """일반 예외 핸들러 (fallback, 양언어 지원)."""
    logger.error(f"Unhandled exception: {exc}", exc_info=True)

    # Accept-Language 헤더에서 언어 감지
    lang = _get_language_from_request(request)

    # 예외를 RAGException으로 래핑
    wrapped_error = wrap_exception(
        exc,
        default_code=ErrorCode.API_001,
        path=str(request.url),
    )

    # 양언어 응답 생성
    return JSONResponse(
        status_code=500,
        content=wrapped_error.to_dict(lang=lang, include_solutions=True),
    )


# 미들웨어 설정
# 배포 환경에서의 CORS 허용 도메인은 환경 변수 ALLOWED_ORIGINS(콤마 구분)로 확장 가능
default_allowed_origins = [
    "http://localhost:3000",
    "http://localhost:3001",
    "http://localhost:5000",
    "http://localhost:5173",
]
env_allowed_origins = os.getenv("ALLOWED_ORIGINS", "")
if env_allowed_origins:
    default_allowed_origins.extend(
        [origin.strip() for origin in env_allowed_origins.split(",") if origin.strip()]
    )

# ✅ H6 보안 패치: allow_methods를 명시적으로 지정 (와일드카드 제거)
app.add_middleware(
    CORSMiddleware,
    allow_origins=default_allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"],
    allow_headers=[
        "Content-Type",
        "Authorization",
        "X-API-Key",
        "X-Session-ID",
        "X-OneRAG-Visitor-ID",
        "Accept-Language",
    ],
)

app.add_middleware(GZipMiddleware, minimum_size=1000)


# API Key 인증 미들웨어 추가
# ⚠️ 주의: 인증 미들웨어는 다른 미들웨어보다 먼저 실행되도록 마지막에 등록
@app.middleware("http")
async def api_key_auth_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """API Key 인증 미들웨어"""
    response = await api_key_auth.authenticate_request(request, call_next)
    return cast(Response, response)


# Rate Limiting Middleware 추가 (IP/Session 기반)
# ⚠️ rate_limiter 인스턴스는 위에서 전역으로 생성됨 (lifespan에서 cleanup task 관리)
from app.middleware.rate_limiter import ChatRateLimitMiddleware, RateLimitMiddleware

app.add_middleware(
    RateLimitMiddleware,
    rate_limiter=rate_limiter,
    excluded_paths=[
        "/health",
        "/ready",
        "/api/health",
        "/api/ready",
        # ✅ P0 보안 패치: Chat API는 전용 ChatRateLimitMiddleware에서 처리
        # (기존에는 body 읽기 충돌로 제외했으나, 전용 미들웨어로 해결)
        "/api/chat",  # ChatRateLimitMiddleware에서 처리
        "/api/chat/session",  # ChatRateLimitMiddleware에서 처리
        "/api/chat/stream",  # ChatRateLimitMiddleware에서 처리
        "/v1/chat/completions",  # ChatRateLimitMiddleware에서 처리
        "/docs",
        "/redoc",
        "/openapi.json",
        "/",
        "/api",
    ],
)

# ✅ P0 보안 패치: Chat API 전용 Rate Limiter (body 읽기 없이 IP+헤더로 제한)
# Chat 요청 1건당 LLM API 1-3회 호출 → 비용 보호 + 서버 부하 보호
app.add_middleware(
    ChatRateLimitMiddleware,
    rate_limiter=rate_limiter,
    ip_limit=CHAT_RATE_LIMIT_IP,
    session_limit=CHAT_RATE_LIMIT_SESSION,
)

# Error Logging Middleware 추가 (모든 에러 자동 로깅)
# ⚠️ 주의: API 로직의 에러만 캡처 (인증/Rate Limit 에러는 제외)
from app.middleware.error_logger import ErrorLoggingMiddleware

app.add_middleware(ErrorLoggingMiddleware)

# 정적 파일 서빙 (있는 경우)
static_path = Path(__file__).parent.parent / "public"
if static_path.exists():
    app.mount("/dashboard", StaticFiles(directory=static_path), name="static")

# 라우터 등록
app.include_router(health.router)
app.include_router(playground_router)
app.include_router(analytics.router, prefix="/api")
app.include_router(chat.router, prefix="/api")
app.include_router(upload.router, prefix="/api")
app.include_router(documents.router, prefix="/api")
app.include_router(image_chat.router, prefix="/api")  # 이미지 채팅 API
app.include_router(admin.router)
app.include_router(admin.websocket_router)
app.include_router(prompts.router)
app.include_router(langsmith_logs.router)
app.include_router(ingest.router, prefix="/api")  # Phase 8: 데이터 적재 API
app.include_router(evaluations.router, prefix="/api/evaluations", tags=["Evaluations"])
app.include_router(monitoring.router, prefix="/api")
app.include_router(tools_router.router, prefix="/api", tags=["Tools"])
app.include_router(weaviate_admin_router.router, tags=["Weaviate Admin"])
app.include_router(admin_eval_router, prefix="/api", tags=["Admin Evaluation"])
app.include_router(websocket_router.router, tags=["WebSocket"])  # ✅ Task 4: WebSocket 채팅
app.include_router(openai_compat_router)  # OpenAI 호환 API (prefix="/v1"은 라우터에 포함)
app.include_router(empty_state_router.router, prefix="/api", tags=["EmptyState"])  # 빈 화면 설정


@app.get("/")
async def root() -> RedirectResponse:
    """루트 엔드포인트 - FastAPI 스웨거 페이지로 리다이렉트"""
    return RedirectResponse(url="/docs")


@app.get("/api")
async def api_info() -> dict[str, Any]:
    """API 정보 엔드포인트"""
    # 모듈 상태 확인
    modules_status = {}
    if hasattr(rag_app, "modules") and rag_app.modules:
        for module_name, module in rag_app.modules.items():
            modules_status[module_name] = "활성화" if module else "비활성화"

    return {
        "name": "OneRAG API",
        "version": APP_VERSION,
        "description": "OneRAG 시스템",
        "status": "운영 중",
        "modules": modules_status,
        "features": [
            "다중 LLM 지원 (GPT-5, Claude, Gemini)",
            "하이브리드 검색 (Dense + Sparse)",
            "LLM 기반 리랭킹",
            "세션 기반 대화 관리",
            "다양한 문서 형식 지원",
        ],
        "endpoints": {
            "건강 상태": "/health",
            "시스템 통계": "/stats",
            "대시보드": "/dashboard",
            "채팅 API": "/api/chat",
            "파일 업로드": "/api/upload",
            "문서 관리": "/api/upload/documents",
            "관리자": "/api/admin",
            "LangSmith 로그": "/api/langsmith/logs",
            "LangSmith 통계": "/api/langsmith/statistics",
            "평가 시스템": "/api/evaluations",
            "평가 통계": "/api/evaluations/stats/summary",
            "Tool Use": "/api/tools",
            "Tool 실행": "/api/tools/{tool_name}/execute",
            "배치 평가 API": "/api/admin/evaluate",
        },
        "usage": {
            "chat_example": {
                "url": "/api/chat",
                "method": "POST",
                "body": {
                    "message": "안녕하세요, 질문이 있어요.",
                    "session_id": "optional_session_id",
                },
            }
        },
    }


@app.middleware("http")
async def log_requests(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """요청 로깅 미들웨어"""
    start_time = asyncio.get_event_loop().time()

    response = await call_next(request)

    process_time = asyncio.get_event_loop().time() - start_time
    logger.info(
        f"{request.method} {request.url.path} - {response.status_code} - {process_time:.3f}s",
        extra={
            "method": request.method,
            "path": str(request.url.path),
            "status_code": response.status_code,
            "process_time": process_time,
            "client_ip": request.client.host if request.client else None,
        },
    )

    return response


def main() -> None:
    """메인 실행 함수"""
    port = int(os.getenv("PORT", 8000))
    host = os.getenv("HOST", "0.0.0.0")

    logger.info(f"🚀 Starting server on {host}:{port}")

    uvicorn.run(
        "main:app",
        host=host,
        port=port,
        reload=os.getenv("DEBUG", "false").lower() == "true",
        reload_excludes=["logs/*", "*.log"],  # 로그 파일 변경 무시
        log_level="info",
    )


if __name__ == "__main__":
    main()
