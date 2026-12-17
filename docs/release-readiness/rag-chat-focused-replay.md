# 실험용 한국어 독해기 속도 기록

16차 회귀 검사에 쓴 설정을 이 브랜치에만 보관한다. 주어진 질의와 원문 인용을 확인하며 서비스 기본값은 바꾸지 않는다. 준비한 로컬 Gemma 4 12B IT Q4_K_M의 파일 지문과 실행 전후 서버 경로를 검사한다. 다른 추론 작업이 진행 중이면 기기 부하에 따라 시간이 달라질 수 있다.

```bash
llama-server -m "$GGUF" --alias onerag-gem --host 127.0.0.1 --port 18779 \
  -c 4096 -np 1 --cache-ram 0 -fa on --reasoning off --no-ui --no-warmup --no-cache-prompt
```

별도 터미널에서 모델과 검증기, E5 경로 및 16차의 원래 데이터 디렉터리를 지정한다. `PANELS`에는 두 자료의 `questions`, `labels`, `corpus` JSON 6개가 있어야 한다. 결과는 새 비공개 폴더에만 저장한다.

```bash
uv run --frozen --extra local-embedding --with mlx==0.31.2 python -m scripts.rag_chat_focused_replay \
  --panels "$PANELS" --model-file "$GGUF" --reader-dir "$READER" \
  --verifier-dir "$VERIFIER" --embedding-dir "$E5" --output "$PRIVATE/run"
```

[120문항 결과](rag-chat-latency-focused.json)에서 중앙값은 4.743초, P95는 9.723초였다. 5건은 10초를 넘었다. 기존 정오 판정이 모두 유지됐지만 KLUE의 한 문항에서 보류가 오답으로 바뀌었다. 이 설정을 기본값으로 권장하지 않는다.

메인 브랜치의 `scripts.rag_korquad_panel`로 만든 표본은 `--panels "$PANELS"` 대신 `--transfer "$PRIVATE/panel.json"`으로 실행한다. 별도 [전이 결과](korquad-focused.json)는 근거 정답 22/40과 올바른 보류 38/40이다. 검색 실패 3건도 포함한다. 보류는 원래 정답 문단을 제외해 구성한 질문이다. 지금부터 해당 문항은 회귀 검사에만 사용한다.
