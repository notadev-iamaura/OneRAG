import { Check, ChevronDown, Clock3, FileText, Layers, TriangleAlert } from 'lucide-react';
import { letter, regression, splitQuote, type Answer, type Pipeline, type Question, type Report } from './experiment';

export type Label = (ko: string, en: string) => string;

function money(usd: number | null) {
  return usd === null ? '—' : '$' + Number(usd.toFixed(8));
}

function reasonText(reason: string, t: Label) {
  const meanings: Record<string, string> = {
    wrong_source: t('기대 출처와 다릅니다.', 'Unexpected source.'),
    wrong_answer: t('기대 답변과 다릅니다.', 'Unexpected answer.'),
    unsupported_answer: t('답이 없는 질문에 답했습니다.', 'Answered an unanswerable question.'),
    no_match: t('질문과 일치하는 검색 결과가 없습니다.', 'No matching passages.'),
    low_coverage: t('기준을 넘은 구절이 없습니다.', 'All hits fell below the coverage threshold.'),
    reader_abstained: t('모델이 답변을 보류했습니다.', 'The reader declined to answer.'),
    invalid_response: t('모델 응답의 형식이나 인용 위치를 확인하세요.', 'Check model response format and citation offsets.'),
    model_error: t('모델 호출이 실패했거나 시간이 초과됐습니다.', 'Model failed or timed out.'),
  };
  return meanings[reason];
}

export function AnswerView({ row, spec, t }: { row: Answer; spec: Pipeline; t: Label }) {
  const e = row.evidence;
  const marked = e && splitQuote(e);
  const error = row.status === 'error';
  return <>
    <div className="pg-answer">
      {e ? <>
        <h3 className={row.answer.length > 32 ? 'long' : ''}>{row.answer}</h3>
        <span className="pg-badge"><Check size={17}/>{t('원문 일치', 'Exact quote')}</span>
      </> : <h3 className={error ? 'pg-error' : ''}>{error
        ? t('검증 오류', 'Verification error') : t('근거 부족', 'Insufficient evidence')}</h3>}
      {row.reason !== 'source_match' && <p className={row.passed === false || error ? 'pg-error' : ''}>
        {reasonText(row.reason, t)}
      </p>}
    </div>
    {e && marked && <section className="pg-cite">
      <span className="pg-muted">{t('근거 (원문)', 'Evidence')}</span>
      <strong><FileText size={18}/>{e.source}</strong>
      <blockquote>{marked[0]}<mark>{marked[1]}</mark>{marked[2]}</blockquote>
    </section>}
    <div className="pg-diagnostics">
      <div className="pg-flex pg-muted">
        <Clock3 size={16}/>{row.latency_ms} ms <span>·</span>
        <Layers size={16}/>{t('출처 ', 'Sources ')}{e ? 1 : 0}
      </div>
      <details>
        <summary><ChevronDown size={17}/>{t('검색 과정', 'Trace')}</summary>
        <div className="pg-trace">
          <p>{spec.model} · {row.tokens ?? '—'} tokens · {money(row.cost)}</p>
          {e && <p>{t('원문 내 답변 위치', 'Answer offsets')} [{e.answer_start}, {e.answer_end})</p>}
          <p>{t('검색 순위 → 최종 순위 · 가중 점수 · 검색어 일치율', 'Initial → final rank · weighted score · term coverage')}</p>
          {row.trace.map((hit, index) => <div key={index}>
            <b>#{hit.rank} → #{index + 1} · {hit.score} · {Math.round(100 * hit.coverage)}%</b>
            {hit.coverage < spec.min_coverage && <span> · {t('기준 미달', 'Filtered')}</span>}
            <p>{hit.source} [{hit.start}, {hit.start + Array.from(hit.text).length})</p>
            <blockquote>{hit.text}</blockquote>
          </div>)}
        </div>
      </details>
    </div>
  </>;
}

export function Benchmark({ report, previous, cases, t }: {
  report: Report; previous: Report | null; cases: Question[]; t: Label;
}) {
  const baseline = report.results[0]?.rows;
  return <>
    <div className="pg-columns">
      {report.results.map(({ rows, summary: s }, i) => {
        const regressions = regression(previous, report, i);
        const lost = rows.flatMap((row, j) => baseline?.[j]?.passed && !row.passed ? [j + 1] : []);
        return <section className="pg-card" key={i}>
          <h2><span className="pg-letter">{letter(i)}</span>{report.pipelines[i]?.model}</h2>
          <dl className="pg-stats">
            <dt>{t('정답 및 지정 출처 일치', 'Answer + required source')}</dt><dd>{s.correct} / {s.answerable}</dd>
            <dt>{t('올바른 답변 보류', 'Correct abstentions')}</dt><dd>{s.abstained} / {s.unanswerable}</dd>
            <dt>{t('검색 후보에 지정 문서 포함', 'Reference file in top K')}</dt><dd>{s.retrieved} / {s.labeled_sources}</dd>
            <dt>{t('오류', 'Errors')}</dt><dd>{s.errors}</dd>
            <dt>P95</dt><dd>{s.p95_ms} ms</dd>
            <dt>{t('토큰 · 추정 비용', 'Tokens · estimated cost')}</dt><dd>{s.tokens ?? '—'} · {money(s.cost)}</dd>
            {i > 0 && <><dt>{t('A 대비 새 실패 문항', 'New failures vs A')}</dt><dd>{lost.join(', ') || '0'}</dd></>}
            {regressions && <><dt>{t('직전 평가 대비 새 실패 문항', 'Regressions since last run')}</dt>
              <dd>{regressions.join(', ') || '0'}</dd></>}
          </dl>
        </section>;
      })}
    </div>
    <section className="pg-card">
      <h2>{t('문항별 결과', 'Inspect each question')}</h2>
      {cases.map((item, j) => <details className="pg-case" key={j}>
        <summary>
          <ChevronDown size={17}/><strong>{j + 1}. {item.question}</strong>
          <span className="pg-flex">{report.results.map(({ rows }, i) =>
            <span className={rows[j]?.passed ? 'pg-badge' : 'pg-error pg-flex'} key={i}>
              {letter(i)} {rows[j]?.passed ? <Check aria-label={t('통과', 'Pass')} size={16}/> :
                <TriangleAlert aria-label={t('실패', 'Failed')} size={16}/>}
            </span>)}</span>
        </summary>
        <p>{t('기대 결과', 'Expected')} · {item.abstain ? t('답변 보류', 'Abstain') : item.expected} {item.source}</p>
        <div className="pg-columns">{report.results.map(({ rows }, i) => {
          const row = rows[j], spec = report.pipelines[i];
          return row && spec && <article className="pg-card" key={i}>
            <span className="pg-letter">{letter(i)}</span>
            <AnswerView row={row} spec={spec} t={t}/>
          </article>;
        })}</div>
      </details>)}
    </section>
  </>;
}
