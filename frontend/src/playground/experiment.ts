import { getAdminAPIBaseURL } from '../services/adminService';
import { getRequiredAdminAuthHeaders } from '../services/authHeaders';

export interface OriginSpan {
  start: number; end: number; page?: number; table?: number; sheet?: string; cell?: string;
}
export interface Source { name: string; text: string; locations?: OriginSpan[] }
export interface Question { question: string; expected?: string; source?: string; second_source?: string; abstain?: boolean; previous_question?: string }
export interface Pipeline {
  search: 'keyword' | 'korean'; model: string; chunk_size: number; top_k: number;
  rerank: boolean; min_coverage: number; usd_per_million: number | null;
}
export interface Profile { pipelines: Pipeline[]; fixed_context: boolean }
export interface Experiment extends Profile { documents: Source[]; cases: Question[] }
export interface Evidence {
  location?: OriginSpan;
  source: string; quote: string; quote_start: number; quote_end: number;
  answer_start: number; answer_end: number;
}
export interface Answer {
  answer: string; evidence: Evidence | null; citations?: Evidence[]; failed_part?: number;
  resolved_question?: string; passed: boolean | null; reason: string;
  latency_ms: number; status: 'matched' | 'insufficient' | 'error';
  trace: { text: string; start: number; source: string; rank: number; score: number; coverage: number;
    filter_reason?: string; missing?: string[]; context?: string[]; conflict_sources?: string[];
    part?: number; position?: number;
  }[];
  tokens: number | null; cost: number | null;
}
interface Summary {
  correct: number; answerable: number; abstained: number; unanswerable: number;
  errors: number; p95_ms: number; tokens: number | null; cost: number | null;
  retrieved: number; labeled_sources: number;
}
export interface Report extends Profile {
  dataset: string;
  results: { rows: Answer[]; summary: Summary }[];
}
export interface Settings { available: string[]; llm: string; generation: string; embedding: string }

export const base: Pipeline = {
  search: 'keyword', model: 'extract', top_k: 5, chunk_size: 400, min_coverage: 0.5,
  rerank: false, usd_per_million: null,
};
export const presets = {
  quick: base,
  support: { ...base, top_k: 3, chunk_size: 220, rerank: true },
  knowledge: { ...base, top_k: 8, chunk_size: 680, rerank: true },
  policy: { ...base, min_coverage: 0.9, rerank: true, top_k: 4 },
  korean: { ...base, search: 'korean' as const, rerank: true },
  private: { ...base, min_coverage: 0.75, chunk_size: 250 },
};
export const initial: Profile = { pipelines: [base, presets.korean], fixed_context: false };
export const publicDemo = document.documentElement.hasAttribute('data-public-demo');
export const localOnly = document.documentElement.hasAttribute('data-playground-only');
export const storageKey = 'onerag:playground:profile:v1';

export function savedProfile(): Profile | null {
  try {
    const raw = JSON.parse(localStorage.getItem(storageKey) ?? 'null');
    if (!raw || typeof raw.fixed_context !== 'boolean' || !Array.isArray(raw.pipelines)
      || raw.pipelines.length < 2 || raw.pipelines.length > 3
      || !raw.pipelines.every((p: Pipeline) => ['keyword', 'korean'].includes(p.search)
        && typeof p.model === 'string' && /^[a-zA-Z0-9_.:/-]{1,100}$/.test(p.model) && Number.isInteger(p.top_k) && p.top_k > 0 && p.top_k <= 8
        && typeof p.rerank === 'boolean' && Number.isInteger(p.chunk_size)
        && p.chunk_size >= 80 && p.chunk_size <= 800
        && Number.isFinite(p.min_coverage) && p.min_coverage >= 0 && p.min_coverage <= 1
        && (p.usd_per_million === null || (Number.isFinite(p.usd_per_million) && p.usd_per_million >= 0 && p.usd_per_million <= 100000)))) return null;
    return { fixed_context: raw.fixed_context, pipelines: raw.pipelines.map((p: Pipeline) => ({
      search: p.search, model: p.model, top_k: p.top_k, chunk_size: p.chunk_size,
      rerank: p.rerank, min_coverage: p.min_coverage, usd_per_million: p.usd_per_million,
    })) };
  } catch { return null; }
}

export function download(name: string, body: unknown) {
  const href = URL.createObjectURL(new Blob([JSON.stringify(body, null, 2)], { type: 'application/json' }));
  const link = document.createElement('a');
  link.download = name;
  link.href = href;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(href), 2000);
}

export function draftQuestions(files: Source[]): Question[] {
  const unique = new Map<string, Question | null>();
  for (const file of files) {
    for (const line of file.text.split(/\r?\n|[;；|]\s*(?=[^:：;；|\r\n]{1,100}[:：](?!\/\/)\s*\S)/)) {
      const fields = /^\s*[-*]?\s*([^:：]{2,160})(?:(?<!\d)[:：]|[:：](?!\d))(?!\/\/)\s*(.{1,300})$/.exec(line);
      if (fields && fields[1]?.trim() && fields[2]?.trim()) {
        const question = fields[1].trim() + '?';
        // A repeated column heading alone cannot identify a row.
        unique.set(question, unique.has(question) ? null : { question, expected: fields[2].trim(), source: file.name });
      }
    }
  }
  return [...unique.values()].filter((v): v is Question => v !== null).slice(0, 30);
}

export function serverOrigin() {
  try { return new URL((localOnly ? '' : getAdminAPIBaseURL()) || '/', window.location.href).origin; }
  catch { return '—'; }
}

export async function request<T>(path: string, body?: Experiment, signal?: AbortSignal, sessionKey = ''): Promise<T> {
  const secured = path !== 'compare';
  if (localOnly && secured) throw new Error('local');
  const url = (localOnly ? '' : getAdminAPIBaseURL()) + '/api/playground/' + path;
  const target = new URL(url, window.location.href);
  if (secured && target.protocol !== 'https:' && !['localhost', '127.0.0.1', '[::1]'].includes(target.hostname)) {
    throw new Error('insecure');
  }
  const json = { 'Content-Type': 'application/json' };
  const key = sessionKey.trim();
  const headers = !secured ? json : key ? { ...json, 'X-API-Key': key } : getRequiredAdminAuthHeaders();
  const response = await fetch(url, {
    method: body ? 'POST' : 'GET',
    headers,
    redirect: 'error', cache: 'no-store', signal: signal ?? null,
    ...(body ? { body: JSON.stringify(body) } : {}),
  });
  if (!response.ok) throw new Error(String(response.status));
  return await response.json() as T;
}

export function regression(previous: Report | null, current: Report, index: number) {
  if (previous?.dataset !== current.dataset) return null;
  const prior = previous.results[index]?.rows;
  if (!prior) return null;
  return current.results[index]?.rows.flatMap((row, i) => prior[i]?.passed && !row.passed ? [i + 1] : []) ?? [];
}

export function splitQuote(e: Evidence) {
  // API offsets are Unicode code points. JS string slicing alone counts surrogate pairs twice.
  const chars = Array.from(e.quote);
  const a = e.answer_start - e.quote_start;
  const b = e.answer_end - e.quote_start;
  return [chars.slice(0,a).join(''), chars.slice(a,b).join(''), chars.slice(b).join('')] as const;
}

export const letter = (i: number) => String.fromCharCode(65 + i);

export function validCases(cases: Question[], docs: Source[]) {
  return Array.isArray(cases) && cases.length > 0 && cases.length <= 30 && cases.every(c =>
    c && typeof c.question === 'string' && c.question.trim() && c.question.length <= 500
    && (c.previous_question === undefined || (typeof c.previous_question === 'string'
      && c.previous_question.trim() && c.previous_question.length <= 500))
    && (c.abstain === undefined || typeof c.abstain === 'boolean')
    && (c.second_source === undefined || (c.source && c.question.includes('각각')
      && docs.some(d => d.name === c.second_source)))
    && (c.abstain ? !c.expected && !c.source && !c.second_source :
      typeof c.expected === 'string' && c.expected.trim() && c.expected.length <= 600
      && (!c.source || docs.some(d => d.name === c.source))));
}

export const emptyCase = () => ({ question: '', expected: '' });
