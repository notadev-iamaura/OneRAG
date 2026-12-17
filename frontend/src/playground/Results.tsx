import { useState } from 'react';
import { Check, ChevronDown, Clock3, FileText, Layers, Search, TriangleAlert } from 'lucide-react';
import { letter, regression, splitQuote, type Answer, type Pipeline, type Question, type Report } from './experiment';
import type { Evidence, Source } from './experiment';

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
    missing_constraints: t('일부 조건이 원문에 없습니다. 모델명, 시점, 항목을 확인하세요.', 'Some constraints are missing. Check the model, period and field.'),
    conflicting_evidence: t('조건이 같은 구절에서 값이 다릅니다. 대상을 더 구체적으로 지정하세요.', 'Equally specific passages disagree. Refine the question.'),
    truncated_field: t('값이 구절 경계에서 잘렸습니다. 구절 길이를 늘려 보세요.', 'A value was cut off. Increase the passage size.'),
    duplicate_evidence: t('두 항목에 대해 각각의 근거를 찾지 못했습니다.', 'The two fields need distinct source spans.'),
    needs_context: t('모델명이나 분기를 질문에 명시하거나 이전 질문을 연결하세요.', 'Specify the model or quarter, or attach the previous question.'),
    reader_abstained: t('모델이 답변을 보류했습니다.', 'The reader declined to answer.'),
    invalid_response: t('모델 응답의 형식이나 인용 위치를 확인하세요.', 'Check model response format and citation offsets.'),
    model_error: t('모델 호출이 실패했거나 시간이 초과됐습니다.', 'Model failed or timed out.'),
  };
  return meanings[reason];
}

function SourceContext({ source, cite, t }: { source: Source; cite: Evidence; t: Label }) {
  const [open, setOpen] = useState(false);
  const origin = cite.location;
  if (!origin || !source.locations) return null;
  const row = origin.cell?.match(/\d+$/)?.[0];
  const parts = source.locations.filter(p => p.page === origin.page && p.table === origin.table
    && p.sheet === origin.sheet && p.cell?.match(/\d+$/)?.[0] === row);
  if (!parts.some(p => p.start === origin.start && p.end === origin.end && p.cell === origin.cell
    && p.start <= cite.answer_start && cite.answer_end <= p.end)) return null;
  const chars = open ? Array.from(source.text) : [];
  const text = (start: number, end: number) => chars.slice(start,end).join('');
  return <details className="pg-context" onToggle={event => setOpen(event.currentTarget.open)}>
    <summary>{row ? t('같은 행의 셀 확인', 'Inspect row') : t('페이지 텍스트 확인', 'Inspect page text')}</summary>
    {open && <div className="pg-context-body" tabIndex={0} role="region"
      aria-label={row ? t('행의 셀 값', 'Row values') : t('페이지 텍스트', 'Page text')}>
      {parts.map(p => <p key={p.start}>
        {p.cell && <b>{p.cell} </b>}
        {p.start === origin.start ? <>
          {text(p.start,cite.answer_start)}<mark>{text(cite.answer_start,cite.answer_end)}</mark>
          {text(cite.answer_end,p.end)}
        </> : text(p.start,p.end)}
      </p>)}
    </div>}
  </details>;
}

export function AnswerView({ row, spec, t, documents = [] }: {
  row: Answer; spec: Pipeline; t: Label; documents?: Source[];
}) {
  const quotes = row.citations ?? (row.evidence ? [row.evidence] : []);
  const sources = new Set(quotes.map(quote => quote.source));
  const conflicts = row.trace.find(hit => hit.conflict_sources?.length)?.conflict_sources;
  const error = row.status === 'error';
  return <>
    <div className="pg-answer">
      {quotes.length ? <>
        <h3 className={row.answer.length > 32 ? 'long' : ''}>{row.answer}</h3>
        <span className={row.passed === false ? 'pg-error pg-flex' : 'pg-badge'}>
          {row.passed === false ? <><TriangleAlert size={17}/>{t('채점 실패', 'Failed')}</> :
            <><Check size={17}/>{quotes.length > 1 ? t('항목별 원문 일치', 'Exact quotes') : t('원문 일치', 'Exact quote')}</>}
        </span>
      </> : <h3 className={error ? 'pg-error' : ''}>{error
        ? t('검증 오류', 'Verification error') : conflicts ? t('근거 충돌', 'Conflicting evidence') : t('근거 부족', 'Insufficient evidence')}</h3>}
      {row.reason !== 'source_match' && <p className={row.passed === false || error ? 'pg-error' : ''}>
        {row.failed_part && <strong>{t('항목 ', 'Part ')}{row.failed_part} · </strong>}{reasonText(row.reason, t)}
      </p>}
      {conflicts && <p className="pg-muted">{t('확인할 출처', 'Check sources')} · {conflicts.join(', ')}</p>}
      {row.resolved_question && <p className="pg-muted">{t('검색한 질문', 'Resolved question')} · {row.resolved_question}</p>}
    </div>
    {quotes.map((e, i) => {
      const marked = splitQuote(e);
      const source = documents.find(d => d.name === e.source);
      return <section key={i} className="pg-cite">
      <span className="pg-muted">{e.location?.cell ? t('근거 (셀 값)', 'Evidence (cell value)') : t('근거 (원문)', 'Evidence')} {quotes.length > 1 ? i + 1 : ''}</span>
      <strong><FileText size={18}/>{e.source}</strong>
      {e.location && <div className="pg-origin">
        {[
          e.location.page && (t('페이지 ', 'Page ') + e.location.page),
          e.location.table && (t('표 ', 'Table ') + e.location.table),
          e.location.sheet && (t('시트 ', 'Sheet ') + e.location.sheet),
          e.location.cell && (t('셀 ', 'Cell ') + e.location.cell),
        ].filter(Boolean).join(' · ')}
      </div>}
      <blockquote>{marked[0]}<mark>{marked[1]}</mark>{marked[2]}</blockquote>
      {source && <SourceContext source={source} cite={e} t={t}/>}
    </section>;
    })}
    <div className="pg-diagnostics">
      <div className="pg-flex pg-muted">
        <Clock3 size={16}/>{row.latency_ms} ms <span>·</span>
        <Layers size={16}/>{conflicts ? t('상충 출처 ', 'Conflicting sources ') : t('출처 ', 'Sources ')}{conflicts?.length ?? sources.size}
      </div>
      <details>
        <summary><ChevronDown size={17}/>{t('검색 과정', 'Trace')}</summary>
        <div className="pg-trace">
          <p>{spec.model} · {row.tokens ?? '—'} tokens · {money(row.cost)}</p>
          {quotes.map((e,i) => <p key={i}>{e.source} · {t('원문 내 답변 위치', 'Answer offsets')} [{e.answer_start}, {e.answer_end})</p>)}
          <p>{t('검색 순위 → 최종 순위 · 가중 점수 · 검색어 일치율', 'Initial → final rank · weighted score · term coverage')}</p>
          {row.trace.map((hit, index) => <div key={index}>
            <b>{hit.part && t('항목 ', 'Part ')}{hit.part} #{hit.rank} → #{hit.position ?? index + 1} · {hit.score} · {Math.round(100 * hit.coverage)}%</b>
            {hit.filter_reason && <p className="pg-filter-reason">{reasonText(hit.filter_reason, t)}</p>}
            {!!hit.missing?.length && <p>{t('찾지 못한 조건', 'Missing terms')} · {hit.missing.join(', ')}</p>}
            {!!hit.context?.length && <p>{t('문서에서 확인한 범위', 'Document scope')} · {hit.context.join(', ')}</p>}
            <p>{hit.source} [{hit.start}, {hit.start + Array.from(hit.text).length})</p>
            <blockquote>{hit.text}</blockquote>
          </div>)}
        </div>
      </details>
    </div>
  </>;
}

export function Benchmark({ report, previous, cases, t, documents = [] }: {
  report: Report; previous: Report | null; cases: Question[]; t: Label; documents?: Source[];
}) {
  const baseline = report.results[0]?.rows;
  const [filter, setFilter] = useState<'all' | 'failed' | 'different' | 'regressed'>('all');
  const [term, setTerm] = useState('');
  const [opened, setOpened] = useState<Set<number>>(() => new Set());
  const prior = report.results.map((_, i) => regression(previous, report, i));
  const regressed = new Set(prior.flatMap(ids => ids ?? []));
  const items = cases.map((item,j) => {
    const rows = report.results.map(group => group.rows[j]);
    const variants = new Set(rows.map(row => JSON.stringify([
      row?.status, row?.answer, row?.evidence?.source, row?.citations?.map(e => e.source),
    ])));
    return { item, j, all: true, failed: rows.some(row => row?.passed === false),
      different: variants.size > 1, regressed: regressed.has(j + 1) };
  });
  const visible = items.filter(entry => entry[filter]
    && entry.item.question.toLowerCase().includes(term.trim().toLowerCase()));
  const filters = [
    ['all', t('전체', 'All')], ['failed', t('실패', 'Failed')],
    ['different', t('결과 차이', 'Different')], ['regressed', t('새 실패', 'Regressions')],
  ] as const;
  return <>
    <div className="pg-columns">
      {report.results.map(({ rows, summary: s }, i) => {
        const regressions = prior[i];
        const total = s.answerable + s.unanswerable;
        const passed = s.correct + s.abstained;
        const percent = total ? Math.round(1000 * passed / total) / 10 : 0;
        const name = report.pipelines[i]?.search === 'korean' ? t('한국어 검색', 'Korean expansion') : t('키워드 검색', 'Keyword search');
        const lost = rows.flatMap((row, j) => baseline?.[j]?.passed && !row.passed ? [j + 1] : []);
        return <section className="pg-card" key={i}>
          <h2><span className="pg-letter">{letter(i)}</span>{name}</h2>
          <p className="pg-muted pg-summary-spec">{report.pipelines[i]?.model} · Top K {report.pipelines[i]?.top_k}
            {report.pipelines[i]?.rerank && t(' · 재정렬', ' · Reranked')}</p>
          <div className="pg-completion"><strong>{percent}%</strong><span>{passed} / {total} {t('통과', 'passed')}</span></div>
          <progress value={passed} max={total || 1} aria-label={letter(i) + t(' 통과율',' pass rate')}/>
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
      <div className="pg-tools">
        <div className="pg-flex" role="group" aria-label={t('문항 필터','Question filters')}>
          {filters.map(([id, label]) => id === 'regressed' && !prior.some(Boolean) ? null :
            <button key={id} aria-pressed={filter === id} onClick={() => setFilter(id)}>{label}
              <span>{items.filter(entry => entry[id]).length}</span>
            </button>)}
        </div>
        <label className="pg-find">
          <Search size={16}/>
          <input type="search" aria-label={t('질문 검색','Search questions')} placeholder={t('질문 검색','Search questions')}
            value={term} onChange={e => setTerm(e.target.value)}/>
        </label>
      </div>
      <span className="sr-only" role="status">{visible.length}{t('개 문항', ' questions')}</span>
      {!visible.length && <p className="pg-empty">{t('조건에 맞는 문항이 없습니다.', 'No matching questions.')}</p>}
      {visible.map(({item,j}) => <details className="pg-case" key={j} open={opened.has(j)}
        onToggle={e => {
          const open = e.currentTarget.open;
          setOpened(old => {
            if (open === old.has(j)) return old;
            const next = new Set(old);
            if (open) next.add(j); else next.delete(j);
            return next;
          });
        }}>
        <summary>
          <ChevronDown size={17}/><strong>{j + 1}. {item.question}</strong>
          {regressed.has(j+1) && <span className="pg-error">{t('새 실패','Regression')}</span>}
          <span className="pg-flex">{report.results.map(({ rows }, i) =>
            <span className={rows[j]?.passed ? 'pg-badge' : 'pg-error pg-flex'} key={i}>
              {letter(i)} {rows[j]?.passed ? <Check aria-label={t('통과', 'Pass')} size={16}/> :
                <TriangleAlert aria-label={t('실패', 'Failed')} size={16}/>}
            </span>)}</span>
        </summary>
        {item.previous_question && <p>{t('이전 질문', 'Previous question')} · {item.previous_question}</p>}
        <p>{t('기대 결과', 'Expected')} · {item.abstain ? t('답변 보류', 'Abstain') : item.expected} {[item.source, item.second_source].filter(Boolean).join(' · ')}</p>
        {opened.has(j) && <div className="pg-columns">{report.results.map(({ rows }, i) => {
          const row = rows[j], spec = report.pipelines[i];
          return row && spec && <article className="pg-card" key={i}>
            <span className="pg-letter">{letter(i)}</span>
            <AnswerView row={row} spec={spec} t={t} documents={documents}/>
          </article>;
        })}</div>}
      </details>)}
    </section>
  </>;
}
