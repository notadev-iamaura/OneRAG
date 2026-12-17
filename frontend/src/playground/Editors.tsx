import { useState } from 'react';
import { FilePlus2, Plus, Trash2 } from 'lucide-react';
import { emptyCase, validCases, draftQuestions, type Question, type Source } from './experiment';
import { acceptedFiles, readSource } from './sourceFiles';
import type { Label } from './Results';

const validDocs = (docs: Source[]) => docs.length <= 10
  && docs.every(d => d.name.trim() && d.name.length <= 160 && d.text.trim() && d.text.length <= 80000)
  && docs.reduce((sum, d) => sum + d.text.length, 0) <= 100000
  && new Set(docs.map(d => d.name)).size === docs.length;

export function Documents({ docs, apply, cancel, sample, t }: {
  docs: Source[]; apply: (items: Source[]) => void; cancel: () => void; sample: () => void; t: Label;
}) {
  const [files, setFiles] = useState(docs);
  const [error, setError] = useState(false);
  const [busy, setBusy] = useState(false);

  async function importFiles(list: File[]) {
    if (!list.length) return;
    setBusy(true);
    setError(false);
    try {
      if (list.length > 10) throw new Error();
      const items: Source[] = [];
      for (const file of list) {
        items.push(await readSource(file));
        if (!validDocs(items)) throw new Error();
      }
      setFiles(items);
    } catch { setError(true); } finally { setBusy(false); }
  }

  return <section className="pg-card pg-form">
    <h2>{t('비교할 문서', 'Documents')}</h2>
    <p>{t('TXT, MD, CSV와 텍스트 PDF, XLSX를 브라우저에서 읽습니다. 최대 10개, 파일당 8만 자, 전체 10만 자까지 가능합니다.',
      'Open TXT, MD, CSV, text PDFs and XLSX in your browser. Up to 10 files, 80k characters each, 100k in total.')}</p>
    <p>{t('PDF·XLSX는 각 5 MiB까지입니다. 표는 첫 행을 제목으로 읽습니다. 수식과 숨긴 시트·행·열은 제외합니다. 텍스트를 수정하면 해당 문서의 위치 정보가 해제됩니다.',
      'PDF/XLSX up to 5 MiB each. The first row supplies headings. Formulas and hidden sheets, rows and columns are skipped. Editing text clears its locations.')}</p>
    <input aria-label={t('파일 선택', 'Choose files')} type="file" multiple accept={acceptedFiles} disabled={busy}
      onChange={e => { void importFiles(Array.from(e.target.files ?? [])); e.target.value = ''; }}/>
    {files.map((doc, i) => <div key={i} className="pg-form">
      <div className="pg-flex">
        <input aria-label={t('문서 이름 ', 'Document name ') + (i + 1)} value={doc.name} maxLength={160}
          onChange={e => setFiles(files.map((d,j) => i === j ? { ...doc, name: e.target.value } : d))}/>
        <button type="button" disabled={busy} onClick={() => setFiles(files.filter((_, j) => j !== i))}
          aria-label={t('목록에서 제외 ', 'Remove ') + (i + 1)}><Trash2 size={18}/></button>
      </div>
      {doc.locations && <span className="pg-muted">{t('위치가 연결된 구절', 'Linked passages')} · {doc.locations.length}</span>}
      <textarea rows={4} aria-label={t('문서 내용 ', 'Document text ') + (i + 1)} value={doc.text}
        onChange={e => setFiles(files.map((d,j) => i === j ? { name: doc.name, text: e.target.value } : d))}/>
    </div>)}
    {(error || !validDocs(files)) && <p className="pg-error" role="alert">{t('파일 형식과 크기, 중복 이름을 확인하세요. 스캔본이나 암호가 설정된 문서는 읽을 수 없습니다.', 'Check format, size and duplicate names. Scans and password-protected files are unsupported.')}</p>}
    <p>{t('적용하면 기존 문항을 비우고 문서에서 새 문항을 제안합니다. 실행할 때 문서를 서버에 보냅니다.',
      'Apply replaces the questions with editable drafts. Running sends the documents to the server.')}</p>
    <div className="pg-flex">
      <button type="button" disabled={busy || files.length >= 10} onClick={() => setFiles([...files, {name: '', text: ''}])}>
        <FilePlus2 size={17}/>{t('문서 추가', 'Add text')}</button>
      <button type="button" onClick={sample}>{t('샘플 복원', 'Restore sample')}</button>
      <button type="button" onClick={cancel}>{t('취소', 'Cancel')}</button>
      <button type="button" className="primary" disabled={busy || !validDocs(files) || !files.length} onClick={() => apply(files)}>
        {t('적용', 'Apply')}</button>
    </div>
  </section>;
}

export function Questions({ docs, cases, update, t }: {
  docs: Source[]; cases: Question[]; update: (value: Question[]) => void; t: Label;
}) {
  const [error, setError] = useState(false);
  async function read(file: File) {
    try {
      if (file.size > 200000) throw new Error();
      const raw = JSON.parse(await file.text());
      const items: Question[] = raw.cases ?? raw;
      if (!validCases(items, docs)) throw new Error();
      update(items.map(c => ({
        question: c.question,
        ...(c.second_source ? {second_source: c.second_source} : {}),
        ...(c.previous_question ? { previous_question: c.previous_question } : {}),
        ...(c.abstain ? {abstain: true} : {expected: c.expected ?? '', ...(c.source ? {source: c.source} : {})}),
      })));
      setError(false);
    } catch { setError(true); }
  }
  return <details className="pg-questions">
    <summary>{t('평가 문항 편집', 'Edit questions')} · {cases.length} / 30</summary>
    <div className="pg-form">
      <p>{t('질문과 정답을 입력하거나 답이 없는 질문에 표시하세요. JSON을 불러오거나 초안을 생성하면 문항을 교체합니다.',
        'Enter an expected answer or mark a question unanswerable. Importing JSON or drafting replaces the list.')}</p>
      <input type="file" aria-label={t('문항 JSON 불러오기', 'Load questions JSON')} accept=".json"
        onChange={e => { const file = e.target.files?.[0]; if (file) void read(file); e.target.value = ''; }}/>
      {error && <p role="alert" className="pg-error">{t('문항 형식과 출처 파일명을 확인하세요.', 'Check the question format and source names.')}</p>}
      {cases.map((item, i) => {
        const change = (value: Question) => update(cases.map((c,j) => i === j
          ? { ...value, ...(item.previous_question ? {previous_question: item.previous_question} : {}) } : c));
        const num = ' ' + (i + 1);
        return <div className="pg-edit" key={i}>
          {item.previous_question && <small className="pg-prior">{t('이전 질문', 'Previous question')} · {item.previous_question}</small>}
          <input maxLength={500} placeholder={t('질문', 'Question')} aria-label={t('질문', 'Question') + num}
            value={item.question} onChange={e => {
              const next = { ...item, question: e.target.value };
              if (!next.question.includes('각각')) delete next.second_source;
              change(next);
            }}/>
          {!item.abstain && <>
            <input maxLength={600} placeholder={t('정답', 'Answer')} aria-label={t('정답', 'Expected') + num}
              value={item.expected ?? ''} onChange={e => change({ ...item, expected: e.target.value })}/>
            <select aria-label={t('출처', 'Source') + num} value={item.source ?? ''}
              onChange={e => change({ question: item.question, expected: item.expected ?? '', ...(e.target.value ? { source: e.target.value, ...(item.second_source ? {second_source:item.second_source} : {}) } : {}) })}>
              <option value="">{t('출처 무관', 'Any file')}</option>
              {docs.map(d => <option key={d.name}>{d.name}</option>)}
            </select>
            {item.source && item.question.includes('각각') && <select
              aria-label={t('두 번째 출처', 'Second source') + num} value={item.second_source ?? ''}
              onChange={e => {
                const next = { ...item };
                if (e.target.value) next.second_source = e.target.value;
                else delete next.second_source;
                change(next);
              }}>
              <option value="">{t('두 번째 출처 무관', 'Any second file')}</option>
              {docs.map(d => <option key={d.name}>{d.name}</option>)}
            </select>}
          </>}
          <label className="pg-flex"><input type="checkbox" checked={!!item.abstain} onChange={e =>
            change(e.target.checked ? { question: item.question, abstain: true } : { ...emptyCase(), question: item.question })}/>
            {t('답 없음', 'No answer')}</label>
          <button type="button" aria-label={t('문항 삭제', 'Remove question') + num} onClick={() => update(cases.filter((_, j) => i !== j))}><Trash2 size={16}/></button>
        </div>;
      })}
      <div className="pg-flex">
        <button type="button" disabled={cases.length >= 30} onClick={() => update([...cases, emptyCase()])}>
          <Plus size={17}/>{t('문항 추가', 'Add question')}</button>
        <button type="button" onClick={() => { const drafts = draftQuestions(docs); update(drafts.length ? drafts : [emptyCase()]); }}>
          {t('문서의 항목과 값으로 초안 생성', 'Draft from key/value lines')}</button>
      </div>
    </div>
  </details>;
}
