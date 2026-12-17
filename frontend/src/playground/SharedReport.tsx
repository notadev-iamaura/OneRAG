import { useState } from 'react';
import { Copy, ExternalLink } from 'lucide-react';
import { letter, type Report } from './experiment';
import type { Label } from './Results';
import { readReport, reportLink } from './share';

export function ShareLink({ report, t }: { report: Report; t: Label }) {
  const link = reportLink(report);
  const [notice, notify] = useState('');
  async function copy() {
    try {
      await navigator.clipboard.writeText(link);
      notify(t('링크를 복사했습니다.', 'Link copied.'));
    } catch {
      notify(t('링크를 선택해서 복사하세요.', 'Select and copy the link manually.'));
    }
  }
  return <section className="pg-card pg-form">
    <h2>{t('비교 보고서 공유', 'Share comparison')}</h2>
    <p>{t('링크를 가진 누구나 공개 Playground에서 검색 설정, 집계 수치와 문항별 판정을 볼 수 있습니다. 원문, 질문, 답변, 모델명은 제외됩니다.',
      'Anyone with the link can view search settings, metrics and per-question outcomes on the public Playground. Documents, questions, answers and model names are omitted.')}</p>
    {link ? <div className="pg-flex">
      <input aria-label={t('읽기 전용 링크', 'Read-only link')} readOnly value={link} onFocus={e => e.target.select()}/>
      <button onClick={copy}><Copy size={16}/>{t('링크 복사', 'Copy link')}</button>
      <a href={link} rel="noreferrer" target="_blank"><ExternalLink size={15}/> {t('보고서 열기', 'View report')}</a>
    </div> : <p role="alert">{t('이 결과로는 공유 링크를 만들 수 없습니다.', 'Cannot share this result.')}</p>}
    {notice && <p role="status">{notice}</p>}
  </section>;
}

export function SharedReport({ hash, t }: { hash: string; t: Label }) {
  const data = readReport(hash);
  const names: Record<string, string> = {
    P: t('통과', 'Pass'), F: t('실패', 'Fail'), E: t('오류', 'Error'),
    M: t('답변', 'Answered'), N: t('보류', 'Abstained'),
  };
  return <main>
    <div className="pg-title pg-flex">
      <div><h1>{t('비교 보고서', 'Comparison report')}</h1><p>OneRAG · {t('읽기 전용', 'Read only')}</p></div>
      <div className="pg-flex">
        {data && <button onClick={() => window.print()}>{t('인쇄 · PDF 저장', 'Print / Save PDF')}</button>}
        <a href="/playground">{t('Playground 열기', 'Open Playground')}</a>
      </div>
    </div>
    {!data ? <p role="alert">{t('유효하지 않거나 잘린 링크입니다. 공유한 사람에게 새 링크를 요청하세요.',
      'Invalid or incomplete link. Ask the sender for a new link.')}</p> : <>
      <p className="pg-muted">{t('공유자가 제공한 요약입니다. 링크 내용은 변경할 수 있으며 원문과 정답을 재검증하지 않습니다.',
        'A sender-provided summary. Links can be edited. Documents and labels have not been rechecked.')}
        {' · '}{data.fixed ? t('검색 결과 고정', 'Shared retrieval') : t('구성별 검색', 'Separate retrieval')}</p>
      <div className="pg-columns">
        {data.columns.map((c, i) => {
          const total = c.positive + c.negative;
          const passed = c.correct + c.abstained;
          return <section key={i} className="pg-card">
            <h2><span className="pg-letter">{letter(i)}</span>
              {c.korean ? t('한국어 검색', 'Korean expansion') : t('키워드 검색', 'Keyword search')}</h2>
            <p className="pg-muted pg-summary-spec">{c.extract ? t('구절 추출', 'Extract') : t('모델', 'Model')} · Top K {c.k}
              {c.rerank && t(' · 재정렬', ' · Reranked')} · {c.chunk}{t('자', ' chars')} · {t('포함률 기준', 'Coverage')} {Math.round(c.coverage*100)}%</p>
            {total ? <>
              <div className="pg-completion"><strong>{Math.round(passed*1000/total)/10}%</strong>
                <span>{passed} / {total} {t('통과', 'passed')}</span></div>
              <progress value={passed} max={total} aria-label={letter(i) + t(' 통과율', ' pass rate')}/>
            </> : <strong>{names[c.outcomes]} · {t('미채점', 'Ungraded')}</strong>}
            <dl className="pg-stats">
              {total > 0 && <>
                <dt>{t('정답 및 지정 출처 일치', 'Answer + required source')}</dt><dd>{c.correct} / {c.positive}</dd>
                <dt>{t('올바른 답변 보류', 'Correct abstentions')}</dt><dd>{c.abstained} / {c.negative}</dd>
                <dt>{t('검색 후보에 지정 문서 포함', 'Reference file in top K')}</dt><dd>{c.found} / {c.labeled}</dd>
              </>}
              <dt>{t('오류', 'Errors')}</dt><dd>{c.errors}</dd><dt>P95</dt><dd>{c.p95} ms</dd>
            </dl>
          </section>;
        })}
      </div>
      <section className="pg-card">
        <h2>{t('문항별 결과', 'Per-question results')}</h2>
        <table className="pg-outcomes">
          <thead><tr><th scope="col">{t('문항', 'Question')}</th>
            {data.columns.map((_, i) => <th key={i} scope="col">{letter(i)}</th>)}</tr></thead>
          <tbody>{Array.from(data.columns[0]!.outcomes, (_, i) =>
            <tr key={i}><th scope="row">{i+1}</th>
              {data.columns.map((c,j) => <td key={j} className={/[FE]/.test(c.outcomes[i]!) ? 'pg-error' : ''}>
                {names[c.outcomes[i]!]}</td>)}</tr>)}</tbody>
        </table>
      </section>
    </>}
  </main>;
}
