import { useCallback, useEffect, useRef, useState } from 'react';
import { Download, FileText, List, Menu, Moon, Play, Save, Scale, SlidersHorizontal, Sun } from 'lucide-react';
import Sidebar from '../components/Sidebar';
import { useConfig } from '../core/useConfig';
import { useIsDarkMode } from '../hooks/useIsDarkMode';
import { useMediaQuery } from '../hooks/useMediaQuery';
import { useMenuMessages } from '../i18n/useMenuLocale';
import { MENU_LOCALES, type MenuLocale } from '../i18n/menuMessages';
import { Documents, Questions } from './Editors';
import { AnswerView, Benchmark, type Label } from './Results';
import { Setup, Selector } from './Setup';
import {
  letter, validCases, emptyCase, download, draftQuestions, initial, localOnly, publicDemo, request, storageKey, serverOrigin,
  type Experiment, type Pipeline, type Question, type Report, type Source,
} from './experiment';
import { catalog, defaultExample, findExample, firstQuestion, type Example } from './examples';
import { SharedReport, ShareLink } from './SharedReport';
import { CommunityLinks } from './CommunityLinks';
import './playground.css';

const referencesPrior = (text: string) => /(?:^|[^가-힣])(?:그|해당|위)\s*(?:모델|제품|분기)/.test(text);
type Tab = 'compare' | 'benchmark' | 'setup';
type Run = { input: Experiment; report: Report };

function TopBar({ openMenu }: { openMenu?: () => void }) {
  const { config } = useConfig();
  const { messages, locale, setLocale } = useMenuMessages();
  const dark = useIsDarkMode();
  useEffect(() => {
    try { document.documentElement.classList.toggle('dark', localStorage.getItem('darkMode') === 'true'); }
    catch { /* Storage is optional. */ }
  }, []);
  function theme() {
    document.documentElement.classList.toggle('dark', !dark);
    try { localStorage.setItem('darkMode', JSON.stringify(!dark)); } catch { /* Session only. */ }
  }
  return <header className="pg-top pg-flex">
    {localOnly || !openMenu ? <img src="/chatbot.svg" alt="" width="26" height="26"/> :
      <button className="pg-mobile" aria-label={messages.nav.expandSidebar} onClick={openMenu}><Menu size={20}/></button>}
    <span>{config.brand.appName}</span><span className="pg-divider">/</span><b>Playground</b>
    <div className="pg-flex">
      <button aria-label={dark ? messages.nav.lightMode : messages.nav.darkMode} onClick={theme}>
        {dark ? <Moon size={18}/> : <Sun size={18}/>}
      </button>
      <select aria-label={messages.language.select} value={locale} onChange={e => setLocale(e.target.value as MenuLocale)}>
        {MENU_LOCALES.map(code => <option key={code} value={code}>{messages.language[code]}</option>)}
      </select>
    </div>
  </header>;
}

function ExportMenu({ run, dismiss, t }: { run: Run; dismiss: () => void; t: Label }) {
  const { input, report } = run;
  return <><ShareLink report={report} t={t}/><section className="pg-card pg-form">
    <h2>{t('실험 내보내기', 'Export experiment')}</h2>
    <p>{t('결과에는 검색한 구절이, 재실행 파일에는 원문과 질문이 들어갑니다. 공유 전에 내용을 확인하세요.',
      'Reports contain retrieved passages. Replay files include full documents and questions. Review before sharing.')}</p>
    <div className="pg-flex">
      <button onClick={() => download('onerag-report.json', report)}>{t('평가 결과', 'Report')} JSON</button>
      <button onClick={() => download('onerag-experiment.json', input)}>{t('전체 재실행', 'Replay all')} JSON</button>
      <button onClick={dismiss}>{t('닫기', 'Close')}</button>
    </div>
    {report.pipelines.map((p,i) => <div className="pg-flex" key={i}>
      <button onClick={() => download('onerag-' + letter(i) + '.json', { ...input, pipelines: [p] })}>
        <Download size={16}/>{letter(i)} · {t('API 요청 본문', 'API payload')}</button>
      <code>POST /api/playground/{p.model === 'extract' ? 'compare' : 'models · X-API-Key'}</code>
    </div>)}
  </section></>;
}

export default function Playground() {
  const [hash, setHash] = useState(window.location.hash);
  const { locale } = useMenuMessages();
  useEffect(() => {
    const changed = () => setHash(window.location.hash);
    window.addEventListener('hashchange', changed);
    return () => window.removeEventListener('hashchange', changed);
  }, []);
  if (!hash.startsWith('#report=')) return <Workspace/>;
  const ko = locale === 'ko';
  return <div className="pg pg-report" lang={ko ? 'ko' : 'en'}>
    <div className="pg-page">
      <TopBar/>
      <SharedReport hash={hash} t={(a,b) => ko ? a : b}/>
    </div>
  </div>;
}

function Workspace() {
  const { locale } = useMenuMessages();
  const t: Label = (ko, en) => locale === 'ko' ? ko : en;
  const small = useMediaQuery('(max-width: 640px)');
  const [desktop, setDesktop] = useState(() => window.innerWidth >= 1024);
  const [mobile, setMobile] = useState(false);
  const [tab, setTab] = useState<Tab>('compare');
  const [editing, setEditing] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [start] = useState(() => findExample(new URLSearchParams(window.location.search).get('example')));
  const [docs, setDocs] = useState<Source[]>(start.documents);
  const [cases, setCases] = useState<Question[]>(start.cases);
  const [query, setQuery] = useState(() => firstQuestion(start, publicDemo));
  const [priorQuestion, setPriorQuestion] = useState('');
  const [linkQuestion, setLinkQuestion] = useState(false);
  const showContext = !!priorQuestion && referencesPrior(query);
  const builtIn = catalog.find(item => item.documents === docs);
  const [sessionKey, setSessionKey] = useState('');
  const [profile, setProfile] = useState(initial);
  const [single, setSingle] = useState<Run | null>(null);
  const [benchmark, setBenchmark] = useState<Run | null>(null);
  const [previous, setPrevious] = useState<Report | null>(null);
  const [pending, setPending] = useState(true);
  const [problem, setProblem] = useState('');
  const [saved, setSaved] = useState(false);
  const active = useRef<AbortController | null>(null);
  const lastBatch = useRef<Report | null>(null);
  const batch = tab === 'benchmark';
  const run = batch ? benchmark : tab === 'compare' ? single : null;
  const { pipelines, fixed_context: fixed } = profile;
  const examples = builtIn === defaultExample
    ? [...cases, {question:'AR-200의 탑재 무게는?'}] : cases;
  const tabs = [
    ['compare', Scale, t('비교', 'Compare')],
    ['benchmark', List, t('일괄 평가', 'Benchmark')],
    ['setup', SlidersHorizontal, t('구성', 'Configure')],
  ] as const;

  const execute = useCallback(async (input: Experiment, multi: boolean, key = '') => {
    active.current?.abort();
    const controller = new AbortController();
    active.current = controller;
    setPending(true);
    setProblem('');
    setExporting(false);
    if (multi) setBenchmark(null); else setSingle(null);
    try {
      const live = input.pipelines.some(p => p.model !== 'extract');
      const report = await request<Report>(live ? 'models' : 'compare', input, controller.signal, key);
      if (controller.signal.aborted) return;
      if (multi) {
        setPrevious(lastBatch.current);
        lastBatch.current = report;
        setBenchmark({ input, report });
      } else {
        setSingle({ input, report });
        const question = input.cases[0]?.question;
        if (question && !referencesPrior(question)) setPriorQuestion(question);
      }
    } catch (err) {
      if (!controller.signal.aborted) setProblem(err instanceof Error ? err.message || 'unknown' : 'unknown');
    } finally {
      if (!controller.signal.aborted) setPending(false);
    }
  }, []);

  useEffect(() => {
    const question = firstQuestion(start, publicDemo);
    void execute({ ...initial, documents: start.documents, cases: [{ question }] }, false);
    return () => active.current?.abort();
  }, [execute, start]);

  function invalidate(scope: 'one' | 'batch' | 'all') {
    active.current?.abort();
    setPending(false);
    if (scope !== 'batch') setSingle(null);
    if (scope !== 'one') setBenchmark(null);
    setExporting(false);
    setProblem('');
  }

  function configure(value: typeof initial) {
    invalidate('all');
    setProfile(value);
    setSaved(false);
  }
  function edit(i: number, value: Partial<Pipeline>) {
    configure({ ...profile, pipelines: pipelines.map((p,j) => i === j ? { ...p, ...value } : p) });
  }
  function save() {
    try { localStorage.setItem(storageKey, JSON.stringify(profile)); setSaved(true); setProblem(''); }
    catch { setProblem('storage'); }
  }
  function replace(items: Source[], restore?: Example) {
    invalidate('all');
    lastBatch.current = null;
    setPrevious(null);
    setLinkQuestion(false);
    setPriorQuestion('');
    const questions = restore?.cases ?? draftQuestions(items);
    const url = new URL(window.location.href);
    if (restore) url.searchParams.set('example', restore.id);
    else url.searchParams.delete('example');
    window.history.replaceState(window.history.state, '', url);
    setDocs(items);
    setCases(questions.length ? questions : [emptyCase()]);
    setQuery(restore ? firstQuestion(restore, publicDemo) : questions[0]?.question ?? '');
    setEditing(false);
  }
  function submit() {
    const question: Question = { question: query.trim() };
    if (!batch && linkQuestion && showContext) question.previous_question = priorQuestion;
    const input = { ...profile, documents: docs, cases: batch ? cases : [question] };
    const models = pipelines.filter(p => p.model !== 'extract').map(p => p.model);
    const calls = models.length * input.cases.length;
    if (pending || invalid || (batch ? !validCases(cases, docs) : !query.trim())) return;
    if (calls > 30) { setProblem('limit'); return; }
    if (models.length && !window.confirm(serverOrigin() + '\n' + t(
      '질문과 검색 구절을 다음 모델에 보냅니다. 요금이 발생할 수 있습니다. 최대 호출 횟수 ',
      'Send questions and retrieved passages to these models? Charges may apply. Maximum calls ',
    ) + calls + '\n' + models.join(', '))) return;
    void execute(input, batch, sessionKey);
  }
  const issues: Record<string, string> = {
    insecure: t('관리자 키는 HTTPS 또는 로컬 주소에서만 사용할 수 있습니다.', 'Use HTTPS or a loopback address for operator credentials.'),
    storage: t('브라우저 저장소를 사용할 수 없습니다.', 'Browser storage unavailable.'),
    limit: t('모델 호출은 한 번에 30회까지 가능합니다. 문항이나 모델 수를 줄이세요.', 'Reduce the number of models or questions to stay within 30 calls.'),
    '422': t('문서 수와 길이, 문항, 모델 이름 및 서버 연결 설정을 확인하세요.', 'Check passage limits, labels, model IDs and server configuration.'),
  };
  const invalid = pipelines.some(p => !/^[a-zA-Z0-9_.:/-]{1,100}$/.test(p.model)
    || (p.usd_per_million !== null && (p.usd_per_million < 0 || p.usd_per_million > 100000)));
  const auth = ['401','403','admin api key is not configured'].includes(problem);
  const toggle = () => small ? setMobile(!mobile) : setDesktop(!desktop);
  return <div className="pg" lang={locale === 'ko' ? 'ko' : 'en'}>
    {!localOnly && <Sidebar open={small ? mobile : desktop} onToggle={toggle}/>}
    <div className="pg-page">
      <TopBar openMenu={toggle}/>
      <main>
        <div className="pg-title pg-flex">
          <div><h1>Playground</h1><p>Build. Compare. Verify.</p></div>
          <div className="pg-flex">
            <button disabled={invalid} onClick={save}><Save size={18}/>{saved ? t('저장됨', 'Saved') : t('구성 저장', 'Save setup')}</button>
            <button aria-expanded={!!run && exporting} disabled={!run} onClick={() => setExporting(!exporting)}>
              <Download size={18}/>{t('내보내기', 'Export')}</button>
          </div>
        </div>
        {publicDemo && <div className="pg-public">
          <p>{t('공개 데모로 문서와 질문을 전송합니다. 개인정보나 기밀은 넣지 마세요.',
            'This demo sends documents and questions to a public server. Use non-sensitive text only.')}</p>
          <a href="/bot">{t('기존 챗봇 열기', 'Open chat')}</a>
        </div>}
        <nav className="pg-tabs" aria-label="Playground">
          {tabs.map(([id, Icon, label]) => <button key={id} aria-pressed={tab === id}
            disabled={pending} onClick={() => { setTab(id); setEditing(false); setExporting(false); setProblem(''); }}>
            <Icon size={18}/>{label}</button>)}
        </nav>
        {exporting && run && <ExportMenu run={run} dismiss={() => setExporting(false)} t={t}/>}
        {problem && <p role="alert" className="pg-error">{auth ? t('구성에서 서버 주소를 확인하고 올바른 관리자 키를 입력하세요.', 'Set a valid operator key.') :
          issues[problem] ?? t('비교 서버에 연결할 수 없습니다. 서버 주소와 실행 상태를 확인하세요.', 'Check the comparison server address and availability.')}</p>}
        {invalid && <p role="alert" className="pg-error">{t('구성에서 모델 ID와 단가를 확인하세요.', 'Check the reader ID and price under Configure.')}</p>}
        {tab === 'setup' ? <Setup sessionKey={sessionKey} setSessionKey={setSessionKey} profile={profile} update={configure} edit={edit} t={t}/> :
          editing ? <Documents docs={docs} apply={replace} cancel={() => setEditing(false)} sample={() => replace(defaultExample.documents, defaultExample)} t={t}/> :
          <>
            <form className="pg-card pg-form" onSubmit={e => { e.preventDefault(); submit(); }}>
              <div className="pg-files pg-flex">
                <FileText size={20}/>
                <strong>{builtIn ? t('샘플 문서', 'Sample files') : t('내 문서', 'My files')} {docs.length}{t('개', '')}</strong>
                {builtIn && <select disabled={pending} className="pg-sample" aria-label={t('예시 선택', 'Choose sample')}
                  value={builtIn.id} onChange={e => {
                    if (cases !== builtIn.cases && !window.confirm(t(
                      '예시를 바꾸면 편집한 문항이 사라집니다. 계속할까요?', 'Switching samples replaces edited questions. Continue?'))) return;
                    const item = findExample(e.target.value);
                    replace(item.documents, item);
                  }}>
                  {catalog.map(item => <option key={item.id} value={item.id}>
                    {t(item.ko, item.en)} · {item.cases.length}{t('문항', ' cases')}
                  </option>)}
                </select>}
                <button type="button" disabled={pending} onClick={() => { setEditing(true); setExporting(false); }}>{t('문서 변경', 'Change files')}</button>
              </div>
              {batch && <fieldset disabled={pending}><Questions docs={docs} cases={cases} update={value => { invalidate('batch'); setCases(value); }} t={t}/></fieldset>}
              <div className="pg-query pg-flex">
                {batch ? <strong>{cases.length}{t('개 문항', ' questions')} × {pipelines.length}{t('개 구성', ' configurations')}</strong> :
                  <input disabled={pending} value={query} placeholder={t('문서에 대해 질문하세요', 'Ask about your documents')} maxLength={500}
                    aria-label={t('질문', 'Question')} list="pg-examples" onChange={e => { invalidate('one'); setQuery(e.target.value); setLinkQuestion(false); }}/>}
                <datalist id="pg-examples">{examples.map((c,i) => <option key={i} value={c.question}/>)}</datalist>
                <button className="primary" type="submit" disabled={pending || invalid || (batch ? !validCases(cases, docs) : !query.trim())}>
                  <Play size={18}/>{pending ? t('실행 중', 'Running') : batch ? t('평가 실행', 'Evaluate') : t('비교 실행', 'Compare now')}</button>
              </div>
              {!batch && showContext && <label className="pg-flex pg-link-question">
                <input type="checkbox" disabled={pending} checked={linkQuestion} onChange={e => {
                  invalidate('one'); setLinkQuestion(e.target.checked);
                }}/>
                {t('이전 질문의 모델명과 분기 사용', 'Use the product and quarter from the previous question')} · {priorQuestion}
              </label>}
              {batch && !validCases(cases, docs) && <p>{t('문항을 열어 질문과 정답을 완성하세요.', 'Complete each question and answer above.')}</p>}
              {!builtIn && <p>{t('문서 수신 서버', 'Documents sent to')} · {serverOrigin()}</p>}
            </form>
            {batch ? benchmark && <Benchmark report={benchmark.report} previous={previous} cases={benchmark.input.cases} documents={benchmark.input.documents} t={t}/> :
              <div className="pg-columns" aria-live="polite">
                {pipelines.map((p, i) => {
                  const row = single?.report.results[i]?.rows[0];
                  const spec = fixed ? pipelines[0] ?? p : p;
                  return <article className="pg-card pg-result" key={i} aria-label={letter(i)}>
                    <Selector t={t} index={i} edit={edit} spec={spec} shared={pending || (fixed && i > 0)}/>
                    {p.model !== 'extract' && <strong>{p.model}</strong>}
                    {row ? <AnswerView row={row} spec={single?.report.pipelines[i] ?? p} documents={single?.input.documents ?? []} t={t}/> :
                      <p className="pg-empty">{pending ? t('근거 검색 중…', 'Retrieving…') : t('비교를 실행해 결과를 확인하세요.', 'Run the comparison to see results.')}</p>}
                  </article>;
                })}
              </div>}
            <p className="pg-muted pg-note">{t('원문 일치는 답변이 인용 구절에 그대로 있다는 뜻입니다. 질문에 맞는 답인지는 직접 확인하세요.',
              'An exact quote confirms a text match. Check whether the passage answers the question.')}
              {batch && t(' 비용은 입력한 평균 단가로 계산합니다. — 표시는 측정값이 없을 때 사용합니다.',
                ' Cost uses the supplied blended rate. A dash indicates missing data.')}</p>
          </>}
        {publicDemo && <CommunityLinks ko={locale === 'ko'}/>}
      </main>
    </div>
  </div>;
}
