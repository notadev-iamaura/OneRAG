# OneRAG 프로젝트 문서 (Documentation)

범용 Advanced RAG 시스템인 **OneRAG**의 공식 문서 저장소입니다.

---

## 🗺️ 문서 인덱스 (Table of Contents)

### 🚀 시작하기 (Get Started)
- [검색기 비교와 재현 방법](framework-benchmark.md) · [반례 제보 및 도입 사례](community.md)
- [외부 한국어 문단 80문항 비교](korquad-transfer.md) · [한국어 채팅 120문항 응답 시간](release-readiness/rag-chat-replay.md)
- **[현재 프로젝트 상태 (STATUS.md)](STATUS.md)**: 최신 CI, 런타임 readiness, quickstart 안전 정책.
- **[설치 및 환경 설정 (SETUP.md)](SETUP.md)**: 시스템 로컬 구축 및 필수 환경 변수 안내.
- **[데이터 적재 가이드 (INGESTION.md)](INGESTION.md)**: Notion API를 통한 지식 베이스 구축 방법.

### 🏗️ 시스템 설계 (Core Design)
- **[시스템 아키텍처 (ARCHITECTURE.md)](ARCHITECTURE.md)**: 전체 구조, 데이터 흐름 및 기술 스택 설명.
- **[개발 가이드 (DEVELOPMENT.md)](DEVELOPMENT.md)**: 코딩 컨벤션, 품질 관리 및 테스트 방법.
- **[API 참조 (API_REFERENCE.md)](API_REFERENCE.md)**: 엔드포인트 및 사용 예시.

### ⚙️ 고도화 가이드 (Advanced)
- **[도메인 가이드 (DOMAIN_GUIDE.md)](DOMAIN_GUIDE.md)**: 도메인별 지식 베이스 구성 및 운영 전략.
- **[프로덕션 준비 검증 (PRODUCTION_READINESS_VERIFICATION.md)](PRODUCTION_READINESS_VERIFICATION.md)**: 배포 전 검증 항목과 운영 리스크 점검.
- **[스트리밍 API 가이드 (streaming-api-guide.md)](streaming-api-guide.md)**: SSE 기반 실시간 응답 사용법.
- **[WebSocket API 가이드 (websocket-api-guide.md)](websocket-api-guide.md)**: 양방향 실시간 채팅 사용법.

### 🔒 보안 및 공급망 (Security)
- **[보안 정책 (SECURITY.md)](../SECURITY.md)**: 취약점 비공개 신고, 지원 범위, 응답 기준.
- **[의존성 triage 가이드 (dependency-triage.md)](security/dependency-triage.md)**: Dependabot 운영과 취약점 업데이트 검증 기준.

### 🤝 오픈소스 운영 (Open Source)
- **[기여 가이드 (CONTRIBUTING.md)](../CONTRIBUTING.md)**: 개발 환경, 품질 게이트, PR 체크리스트.
- **[지원 안내 (SUPPORT.md)](../SUPPORT.md)**: 질문, 버그, 기능 요청, 보안 이슈 채널.
- **[행동 규범 (CODE_OF_CONDUCT.md)](../CODE_OF_CONDUCT.md)**: 협업 원칙과 커뮤니티 기준.

---

## 📁 디렉토리 구조
- `docs/`: 필수 최신 문서 보관.
- `docs/plans/`: 과거 계획서와 설계 기록.
- `docs/release-readiness/`: 릴리스 준비 작업의 역사적 실행 기록.
- `docs/security/`, `docs/standards/`: 보안/운영 표준 문서.

**최종 업데이트**: 2026-05-13
