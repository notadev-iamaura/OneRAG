import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { ConfigProvider } from '../core/ConfigProvider';
import { FeatureProvider } from '../core/FeatureProvider';
import Playground from './Playground';
import { CommunityLinks } from './CommunityLinks';
import { AnswerView, Benchmark } from './Results';
import { axe } from '../test/axeHelper';
import {
  base, draftQuestions, initial, regression, request, savedProfile, splitQuote, storageKey,
  validCases, type Report,
} from './experiment';
import sample from './sample.json';
import { readReport, reportLink } from './share';

const quote = '🤖 기준: 50 kg';
const evidence = { source: 'manual', quote, quote_start: 11, quote_end: 22, answer_start: 17, answer_end: 22 };
const row = { answer: '50 kg', status: 'matched', evidence, passed: true, trace: [],
  reason: 'source_match', latency_ms: 1, cost: 0, tokens: 0 } as const;
const summary = {correct: 1, answerable: 1, abstained: 0, unanswerable: 0, errors: 0,
  p95_ms: 1, tokens: 0, cost: 0, retrieved: 1, labeled_sources: 1 };
const result = { rows: [{...row, trace: []}], summary };
const report: Report = { ...initial, dataset: 'hash', results: [result, result] };
const button = (name: string) => screen.getByRole('button', { name });
const start = async () => {
  const fetchMock = vi.fn().mockImplementation(async () => Response.json(report));
  vi.stubGlobal('fetch', fetchMock);
  render(<MemoryRouter><ConfigProvider><FeatureProvider><Playground/></FeatureProvider></ConfigProvider></MemoryRouter>);
  await screen.findAllByText('원문 일치');
  return fetchMock;
};

afterEach(() => {
  window.history.replaceState(null, '', '/playground');
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe('Playground', () => {
  it('links to public resources without copying the local URL or report', () => {
    window.history.replaceState(null, '', '/playground?question=private#report-hidden');
    const { rerender } = render(<CommunityLinks ko/>);
    const paths = ['blob/main/docs/framework-benchmark.md',
      'blob/main/docs/community.md',
      'issues/new?template=playground_case.yml', 'issues/new?template=adoption.yml'];
    const links = screen.getAllByRole('link');
    expect(links.map(link => link.getAttribute('href'))).toEqual(
      paths.map(path => 'https://github.com/notadev-iamaura/OneRAG/' + path));
    for (const link of links) {
      expect(link).toHaveAttribute('rel', 'noopener noreferrer');
      expect(link).toHaveAttribute('target', '_blank');
    }
    expect(screen.getByRole('link', {name:'반례 제보'})).toBeVisible();
    expect(screen.getByRole('link', {name:'기여 가이드'})).toBeVisible();
    rerender(<CommunityLinks ko={false}/>);
    expect(screen.getByRole('link', {name:'Contribution guide'})).toHaveAttribute('href',
      'https://github.com/notadev-iamaura/OneRAG/blob/main/docs/community.md#english');
    expect(screen.getByRole('link', {name:'Framework comparison'})).toHaveAttribute('href',
      'https://github.com/notadev-iamaura/OneRAG/blob/main/docs/framework-benchmark.md#english');
    expect(screen.getByRole('link', {name:'Share a use case'})).toBeVisible();
  });

  it('does not add public submission links to private workspaces', async () => {
    await start();
    expect(screen.queryByRole('navigation', {name:'OneRAG 커뮤니티'})).not.toBeInTheDocument();
  });

  it('opens only the cited row on the matching sheet and removes stale locations', async () => {
    const location = {sheet:'북쪽', cell:'B5',start:17,end:22};
    const data = {...row,trace:[],evidence:{...evidence,location}};
    const source = {name:'manual',text:'PW42       ' + quote + '\n다른 시트',
      locations:[{...location,cell:'A5',start:0,end:4}, location, {...location,sheet:'남쪽',start:23,end:29}]};
    const { rerender } = render(<AnswerView row={data} spec={base} t={ko=>ko} documents={[source]}/>);
    fireEvent.click(screen.getByText('같은 행의 셀 확인'));
    const context = await screen.findByRole('region',{ name:'행의 셀 값' });
    expect(context).toHaveTextContent('A5 PW42');
    expect(context).toHaveTextContent('B5 50 kg');
    expect(context).not.toHaveTextContent('다른 시트');
    rerender(<AnswerView row={data} spec={base} t={ko=>ko} documents={[{name:'manual',text:'수정본'}]}/>);
    expect(screen.queryByText('같은 행의 셀 확인')).toBeNull();
  });

  it('creates a bounded summary without documents, model names, traces or identifiers', async () => {
    const mock = await start();
    fireEvent.click(button('내보내기'));
    const link = (screen.getByLabelText('읽기 전용 링크') as HTMLInputElement).value;
    expect(link).toEqual(reportLink(report));
    const hash = new URL(link).hash;
    expect(readReport(hash)?.columns[0]?.outcomes).toEqual('P');
    const changed = structuredClone(report);
    changed.dataset = 'secret';
    changed.results[0]!.rows[0]!.answer = 'private';
    Object.assign(changed.results[0]!.summary, { text: 'private' });
    expect(reportLink(changed)).toBe(link);
    const privateLinks = ['org/secret', 'private'].map(model => reportLink({
      ...report, pipelines: report.pipelines.map(p => ({...p, model})),
    }));
    expect(privateLinks[0]).toBe(privateLinks[1]);
    expect(mock).toHaveBeenCalledTimes(1);
    expect(readReport(hash.slice(0,-4))).toBeNull();
    expect(readReport('#report=v1.'+'z'.repeat(3100))).toBeNull();
    const data = readReport(hash)!;
    data.columns[0]!.correct = 0;
    expect(readReport('#report=v1.'+btoa(JSON.stringify(data)).replace(/=+$/, ''))).toBeNull();
  });

  it('displays a read-only report without submitting a comparison even on malformed links', async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal('fetch', fetchMock);
    window.history.replaceState(null, '', '/playground'+new URL(reportLink(report)).hash);
    const { container } = render(<MemoryRouter><ConfigProvider><FeatureProvider><Playground/></FeatureProvider></ConfigProvider></MemoryRouter>);
    expect(screen.getAllByText('100%')).toHaveLength(2);
    expect(screen.getByRole('table')).toBeInTheDocument();
    await act(async () => {
      expect((await axe(container)).violations.map(v => v.id)).toEqual([]);
    });
    window.history.replaceState(null, '', '/playground#report=bad');
    fireEvent(window, new HashChangeEvent('hashchange'));
    expect(await screen.findByRole('alert')).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('renders Unicode offsets and invalidates a result after a query change', async () => {
    const mock = await start();
    expect(mock.mock.calls[0]?.[0]).toContain('/api/playground/compare');
    expect(screen.getAllByText('50 kg', {selector:'mark'})).toHaveLength(2);
    expect(splitQuote(evidence)).toEqual(['🤖 기준: ', '50 kg', '']);
    fireEvent.change(screen.getByLabelText('질문'), {target:{value:'충전 시간은?'}});
    expect(screen.queryAllByText('원문 일치')).toHaveLength(0);
    expect(button('내보내기')).toBeDisabled();
    fireEvent.click(button('비교 실행'));
    await waitFor(() => expect(mock).toHaveBeenCalledTimes(2));
    expect(JSON.parse(mock.mock.calls[1]?.[1].body).cases).toEqual([{ question:'충전 시간은?' }]);
  });

  it('never includes a key in saved setup, offline requests or the model body', async () => {
    const saved = vi.spyOn(localStorage, 'setItem');
    const mock = await start();
    const approve = vi.spyOn(window, 'confirm').mockReturnValue(false);
    fireEvent.click(button('구성'));
    fireEvent.change(screen.getByLabelText(/이번 화면에서만/), {target:{value:'ephemeral-test-value'}});
    fireEvent.change(screen.getAllByLabelText(/모델 · extract/)[0]!, {target:{value:'ollama/local'}});
    fireEvent.click(screen.getByRole('checkbox', {name:/A의 검색/}));
    fireEvent.click(button('구성 저장'));
    const profile = saved.mock.calls.find(call => call[0] === storageKey)?.[1];
    expect(profile).toContain('ollama/local');
    expect(profile).not.toContain('ephemeral-test-value');
    expect(profile).not.toContain('documents');
    expect(JSON.stringify(mock.mock.calls[0])).not.toContain('X-API-Key');
    fireEvent.click(button('비교'));
    expect(screen.getByLabelText('검색 방식 B')).toBeDisabled();
    fireEvent.click(button('비교 실행'));
    expect(approve).toHaveBeenCalledTimes(1);
    expect(mock).toHaveBeenCalledTimes(1);
    approve.mockReturnValue(true);
    fireEvent.click(button('비교 실행'));
    await screen.findAllByText('원문 일치');
    expect(mock.mock.calls[1]?.[0]).toContain('/api/playground/models');
    expect(mock.mock.calls[1]?.[1].headers['X-API-Key']).toBe('ephemeral-test-value');
    expect(mock.mock.calls[1]?.[1].body).not.toContain('ephemeral-test-value');
  });

  it('supports changing documents and editing drafts without automatically running them', async () => {
    const mock = await start();
    fireEvent.click(button('문서 변경'));
    fireEvent.click(button('목록에서 제외 2'));
    fireEvent.change(screen.getByLabelText('문서 내용 1'), {target:{value:'공휴일: 휴무'}});
    fireEvent.click(button('적용'));
    expect(screen.getByLabelText('질문')).toHaveValue('공휴일?');
    fireEvent.click(button('일괄 평가'));
    fireEvent.click(screen.getByText(/평가 문항 편집/));
    fireEvent.click(button('문항 추가'));
    expect(mock).toHaveBeenCalledTimes(1);
    expect(button('평가 실행')).toBeDisabled();
    fireEvent.click(button('문항 삭제 2'));
    fireEvent.click(button('평가 실행'));
    await screen.findByText('문항별 결과');
    expect(JSON.parse(mock.mock.calls[1]?.[1].body).cases).toEqual([
      {question:'공휴일?',expected:'휴무',source:'product_spec.md'},
    ]);
  });

  it('displays server errors and prevents an invalid export', async () => {
    const mock = await start();
    mock.mockResolvedValueOnce(new Response('',{status:422}));
    fireEvent.click(button('비교 실행'));
    expect(await screen.findByRole('alert')).toHaveTextContent('모델 이름');
    expect(button('내보내기')).toBeDisabled();
  });

  it('compares like datasets, including a newly failed row', () => {
    const now = { ...report, results: [{...result, rows:[{...row, trace:[], passed:false}]}] };
    expect(regression(report,now,0)).toEqual([1]);
    expect(regression({...report,dataset:'different'},now,0)).toBeNull();
    expect(regression(null,now,0)).toBeNull();
  });

  it('validates imported questions and saved profiles', () => {
    expect(validCases(sample.cases, sample.documents)).toBe(true);
    expect(validCases([{question:'q', expected:'a', source:'unknown'}], sample.documents)).toBe(false);
    expect(validCases([{question:'q', expected:'a', abstain:true}], sample.documents)).toBe(false);
    expect(draftQuestions([{name:'d', text:'label：value\nnot structured'}])).toEqual([
      {question:'label?',expected:'value',source:'d'},
    ]);
    const storage = vi.spyOn(localStorage,'getItem');
    storage.mockReturnValue(JSON.stringify({...initial,secret:'discard'}));
    expect(savedProfile()).toEqual(initial);
    storage.mockReturnValue(JSON.stringify({...initial, pipelines:[base,{...base, top_k: 0}]}));
    expect(savedProfile()).toBeNull();
    storage.mockReturnValue('malformed');
    expect(savedProfile()).toBeNull();
  });

  it.each([
    ['support', '토요일 고객센터 운영시간은?', 2],
    ['specs', 'MX-12의 탑재 무게는?', 2],
    ['policy', '2026년 교육비 정산 증빙은?', 3],
  ] as const)('opens %s without passing answer labels to the interactive query', async (id, question, count) => {
    window.history.replaceState(null, '', '/playground?example=' + id);
    const mock = await start();
    expect(screen.getByLabelText('예시 선택')).toHaveValue(id);
    expect(screen.getByLabelText('질문')).toHaveValue(question);
    const first = JSON.parse(mock.mock.calls[0]?.[1].body);
    expect(first.cases).toEqual([{question}]);
    expect(first.documents).toHaveLength(count);
    fireEvent.click(button('일괄 평가'));
    fireEvent.click(button('평가 실행'));
    await screen.findByText('문항별 결과');
    const batch = JSON.parse(mock.mock.calls[1]?.[1].body);
    expect(batch.cases).toHaveLength(6);
    expect(batch.cases.filter((c: {abstain?: boolean}) => c.abstain)).toHaveLength(2);
    fireEvent.change(screen.getByLabelText('예시 선택'), {target:{value:'challenge'}});
    expect(window.location.search).toBe('?example=challenge');
    expect(screen.queryByText('문항별 결과')).toBeNull();
  });

  it('ignores unrecognized example IDs', async () => {
    window.history.replaceState(null, '', '/playground?example=constructor');
    await start();
    expect(screen.getByLabelText('예시 선택')).toHaveValue('quick');
  });

  it('loads the counterexamples without sending documents until the operator runs a query', async () => {
    const mock = await start();
    fireEvent.change(screen.getByLabelText('예시 선택'), {target:{value:'challenge'}});
    expect(mock).toHaveBeenCalledTimes(1);
    fireEvent.click(button('일괄 평가'));
    expect(screen.getByText(/30개 문항/)).toBeInTheDocument();
    fireEvent.click(button('평가 실행'));
    await screen.findByText('문항별 결과');
    const payload = JSON.parse(mock.mock.calls[1]?.[1].body);
    expect(payload.documents).toHaveLength(5);
    expect(payload.cases).toHaveLength(30);
    expect(payload.cases.filter((q: {abstain?: boolean}) => q.abstain)).toHaveLength(13);
  });

  it('only attaches a question on explicit selection and clears it on file changes', async () => {
    const mock = await start();
    fireEvent.change(screen.getByLabelText('질문'), {target:{value:'그 모델의 충전 시간은?'}});
    const checkbox = screen.getByRole('checkbox', {name:/이전 질문/});
    expect(checkbox).not.toBeChecked();
    fireEvent.click(checkbox);
    fireEvent.click(button('비교 실행'));
    await screen.findAllByText('원문 일치');
    const data = JSON.parse(mock.mock.calls[1]?.[1].body);
    expect(data.cases[0].previous_question).toBe(sample.cases[0]?.question);
    fireEvent.change(screen.getByLabelText('예시 선택'), {target:{value:'challenge'}});
    fireEvent.change(screen.getByLabelText('질문'), {target:{value:'그 모델의 충전 시간은?'}});
    expect(screen.queryByText(/이전 질문의 모델명/)).toBeNull();
  });

  it('filters changed and newly failing rows with original numbering and accessible controls', async () => {
    const bad = {...row, status:'insufficient' as const, trace:[], evidence:null, answer:'', reason:'conflicting_evidence', passed:false};
    const previous = {...report,results:[result, result]};
    const changed = {...report,results:[
      {...result,rows:[bad, result.rows[0]!]},
      {...result,rows:[result.rows[0]!,result.rows[0]!]},
    ]};
    const {container}=render(<Benchmark report={changed} previous={previous}
      cases={[{question:'요금은?',expected:'50 kg'}, {question:'중량은?',expected:'50 kg'}]} t={ko=>ko}/>);
    fireEvent.click(screen.getByRole('button',{name:/새 실패/}));
    expect(screen.getByText('1. 요금은?')).toBeInTheDocument();
    expect(screen.queryByText('2. 중량은?')).toBeNull();
    fireEvent.click(screen.getByRole('button',{name:/결과 차이/}));
    fireEvent.change(screen.getByLabelText('질문 검색'),{target:{value:'중량'}});
    expect(screen.getByText(/조건에 맞는 문항/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button',{name:/전체/}));
    expect(screen.getByText('2. 중량은?')).toBeInTheDocument();
    const scan = await axe(container, {rules:{'color-contrast':{enabled:false}}});
    expect(scan.violations.map(v=>v.id)).toEqual([]);
  });

  it('highlights distinct spans and distinguishes scoring errors from exact text', () => {
    const second={...evidence,source:'guide', quote:'🤖 기준: 10 kg'};
    const paired={...row,trace:[],evidence:null,citations:[evidence,second],answer:'50 kg, 10 kg'};
    const {container, rerender} = render(<AnswerView row={paired} spec={base} t={ko=>ko}/>);
    expect(Array.from(container.querySelectorAll('mark'),node=>node.textContent)).toEqual(['50 kg','10 kg']);
    rerender(<AnswerView row={{...paired,passed:false,reason:'wrong_source'}} spec={base} t={ko=>ko}/>);
    expect(screen.getByText('채점 실패')).toBeInTheDocument();
    expect(screen.queryByText('항목별 원문 일치')).toBeNull();
  });

  it('avoids inventing draft questions from times and URL schemes', () => {
    expect(draftQuestions([{name:'q',text:'https://example.org\nMeeting at 09:00\n가격: 3 USD | 속도: 2 m/s'}]))
      .toEqual([{question:'가격?',expected:'3 USD',source:'q'},{question:'속도?',expected:'2 m/s',source:'q'}]);
  });

  it('rejects a protected request before network access without a key', async () => {
    const mock = vi.fn();
    vi.stubGlobal('fetch', mock);
    await expect(request('settings')).rejects.toThrow(/key/);
    expect(mock).not.toHaveBeenCalled();
  });
});
