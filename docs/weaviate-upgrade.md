# Weaviate 1.41.3으로 이전하기

새 빈 볼륨은 Compose가 자동으로 준비한다. 기존 데이터가 있고 `.onerag-weaviate-1.41` 파일이 없으면 시작 스크립트가 서버 실행 전에 종료 코드 78로 멈춘다. 기존 볼륨 이름과 인증 설정은 그대로 유지한다. 이 파일은 관리자가 이전을 확인했다는 표시이며 DB 버전을 검사하는 기능은 없다.

## 운영 데이터가 있을 때

1. 기존 버전에서 쓰기와 색인 작업을 중단한다. Weaviate 버전, 컬렉션별 문서 수, 스키마, 벡터 차원과 대표 검색 결과를 기록한다. [공식 백업 절차](https://docs.weaviate.io/deploy/configuration/backups)로 백업한 후 다른 환경에서 복원 검증을 마친다. 서버를 정상 종료한 뒤 기존 볼륨은 보존하고 복사본을 준비한다. `docker compose down -v`는 데이터를 삭제하므로 사용하지 않는다.
2. 원본 문서를 보유한 경우 새 1.41.3 볼륨에서 재색인하는 방법도 있다. 새 볼륨과 다른 포트를 사용하고 기존 DB와 분리한다. Compose에 고정된 볼륨 이름이 있으므로 프로젝트 이름만 바꿔서는 분리되지 않는다. 키와 임베딩 모델, 스키마를 확인한 뒤 샘플 데이터 자동 적재 없이 실제 문서를 색인한다.
3. 볼륨을 이전하는 경우 격리된 복사본에서 [공식 이전 가이드](https://docs.weaviate.io/deploy/migration)를 따른다. 현재 마이너 버전의 마지막 패치를 적용한 뒤 마이너 버전을 한 단계씩 올린다. 1.27에서 출발한다면 1.28, 1.29 순으로 1.40까지 올린다. 각 단계에서 해당 버전의 최신 패치를 쓰고 준비 상태, 문서 수와 검색 결과가 맞는지 확인한다. 1.40부터 새 컬렉션은 벡터 설정을 명시해야 한다. OneRAG의 문서 스키마는 외부 제공 벡터를 명시한다.
4. 복사본의 1.40 검증을 마치고 DB를 정상 종료한 후, 다음 배포용 볼륨의 데이터 디렉터리에만 빈 파일 `.onerag-weaviate-1.41`을 만든다. 이미 1.41에서 검증된 볼륨을 가져왔을 때도 같다. 예전 원본 볼륨에는 표시하지 않는다. 운영 Compose는 기본적으로 `onerag_prod_weaviate_data`를 사용하므로 배포 설정의 실제 마운트 대상을 먼저 대조한다.
5. 1.41.3에서 준비 상태와 인증, 컬렉션별 문서 수, 한국어 검색, 벡터 검색, 재시작 후 조회를 확인한다. 검증을 마친 뒤에만 API 트래픽과 쓰기를 재개한다. 문제가 있으면 쓰기를 멈추고 원래 서버와 보존한 원본 볼륨으로 복귀한다. 이전된 디렉터리에 구버전 이미지를 연결하지 않는다.

Railway에서 Docker 이미지만 바꾸면 Compose 시작 스크립트가 실행되지 않는다. 같은 사전 검증을 직접 수행한다. [1.41.3 릴리스](https://github.com/weaviate/weaviate/releases/tag/v1.41.3)와 [알려진 이전 이슈](https://docs.weaviate.io/weaviate/release-notes/known-issues)를 참고한다.

## Existing volumes

Compose starts empty volumes automatically. Exit code 78 protects unverified data. Stop writes, back up and verify a restore. Preserve the original volume. Use a separate new volume for reindexing, or migrate an isolated copy one minor release at a time through the latest 1.40 patch using the [official guide](https://docs.weaviate.io/deploy/migration). Only after verifying and stopping that copy, place an empty `.onerag-weaviate-1.41` file in its data directory. Check the actual named volume, readiness, authentication, counts and search after starting 1.41.3. Roll back to the original server with its original volume. Direct image deployments such as Railway do not use the Compose guard.
