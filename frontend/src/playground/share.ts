import type { Report } from './experiment';

const viewer = 'https://demo-frontend-production-3c93.up.railway.app/playground';

interface Column {
  korean: boolean;
  rerank: boolean;
  extract: boolean;
  k: number;
  chunk: number;
  coverage: number;
  correct: number;
  positive: number;
  abstained: number;
  negative: number;
  found: number;
  labeled: number;
  errors: number;
  p95: number;
  outcomes: string;
}
interface Snapshot { fixed: boolean; columns: Column[] }

const count = (v: number, high: number, low = 0) => Number.isInteger(v) && v >= low && v <= high;

function validColumn(c: Column) {
  if (!c || typeof c.outcomes !== 'string' || !/^[PFEMN]{1,30}$/.test(c.outcomes)) return false;
  const total = c.outcomes.length;
  return [c.korean, c.rerank, c.extract].every(v => typeof v === 'boolean')
    && count(c.k, 8, 1) && count(c.chunk, 800, 80)
    && Number.isFinite(c.coverage) && c.coverage >= 0 && c.coverage <= 1
    && Number.isFinite(c.p95) && c.p95 >= 0
    && count(c.positive, total) && count(c.negative, total)
    && count(c.correct, c.positive) && count(c.abstained, c.negative)
    && count(c.labeled, c.positive) && count(c.found, c.labeled)
    && (c.positive + c.negative === total || (total === 1 && c.positive + c.negative === 0))
    && c.errors === c.outcomes.split('E').length - 1
    && c.correct + c.abstained === c.outcomes.split('P').length - 1
    && !(c.positive + c.negative ? /[MN]/ : /[PF]/).test(c.outcomes);
}

// Only fixed labels and numeric measurements cross the sharing boundary.
// Never spread a server object here, even a summary. No free text or model IDs.
export function reportLink(report: Report): string {
  const columns = report.results.map(({ rows, summary: s }, index) => {
    const spec = report.pipelines[index]!;
    return {
      korean: spec.search === 'korean', rerank: spec.rerank, extract: spec.model === 'extract',
      k: spec.top_k, chunk: spec.chunk_size, coverage: spec.min_coverage,
      correct: s.correct, positive: s.answerable, abstained: s.abstained, negative: s.unanswerable,
      found: s.retrieved, labeled: s.labeled_sources, errors: s.errors, p95: s.p95_ms,
      outcomes: rows.map(r => r.status === 'error' ? 'E' : r.passed === true ? 'P'
        : r.passed === false ? 'F' : r.status === 'matched' ? 'M' : 'N').join(''),
    };
  });
  const snapshot = { fixed: report.fixed_context, columns };
  if (!validSnapshot(snapshot)) return '';
  const encoded = btoa(JSON.stringify(snapshot)).replaceAll('+','-').replaceAll('/','_').replace(/=+$/, '');
  return viewer + '#report=v1.' + encoded;
}

function validSnapshot(s: Snapshot): boolean {
  if (!s || typeof s.fixed !== 'boolean' || !Array.isArray(s.columns)
    || !count(s.columns.length, 3, 1) || !s.columns.every(validColumn)) return false;
  const first = s.columns[0]!;
  return s.columns.every(c => c.positive === first.positive && c.negative === first.negative
    && c.labeled === first.labeled && c.outcomes.length === first.outcomes.length);
}

export function readReport(hash: string): Snapshot | null {
  if (hash.length > 3000 || !/^#report=v1\.[a-zA-Z0-9_-]+$/.test(hash)) return null;
  try {
    const data = atob(hash.split('.')[1]!.replaceAll('-','+').replaceAll('_','/'));
    const result = JSON.parse(data);
    return validSnapshot(result) ? result : null;
  } catch { return null; }
}
