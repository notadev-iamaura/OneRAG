import { afterEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { ConfigProvider } from '../core/ConfigProvider';
import { FeatureProvider } from '../core/FeatureProvider';
import Playground from './Playground';
import {
  base, draftQuestions, initial, regression, request, savedProfile, splitQuote, storageKey,
  validCases, type Report,
} from './experiment';
import sample from './sample.json';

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
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe('Playground', () => {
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

  it('rejects a protected request before network access without a key', async () => {
    const mock = vi.fn();
    vi.stubGlobal('fetch', mock);
    await expect(request('settings')).rejects.toThrow(/key/);
    expect(mock).not.toHaveBeenCalled();
  });
});
