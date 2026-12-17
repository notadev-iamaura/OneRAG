import type { Question, Source } from './experiment';
import quick from './sample.json';
import challenge from './counterexamples.json';
import support from './support.json';
import specs from './specs.json';
import policy from './policy.json';

export interface Example {
  id: string;
  ko: string;
  en: string;
  documents: Source[];
  cases: Question[];
  featured?: number;
}

export const defaultExample: Example = { id: 'quick', ko: '기본 예시', en: 'Quick start', ...quick };
export const catalog: Example[] = [
  defaultExample,
  { id: 'support', ko: '고객센터 · 반품과 상담', en: 'Support · Returns and hours', ...support, featured: 3 },
  { id: 'specs', ko: '제품 사양서 · 모델 비교', en: 'Product specs · Model numbers', ...specs },
  { id: 'policy', ko: '사내 규정 · 상충하는 증빙', en: 'HR policy · Conflicting rules', ...policy, featured: 4 },
  { id: 'challenge', ko: '조건과 충돌', en: 'Constraints', ...challenge },
];

export function findExample(id: string | null): Example {
  return catalog.find(item => item.id === id) ?? defaultExample;
}

export function firstQuestion(item: Example, hosted: boolean): string {
  if (hosted && item === defaultExample) return 'AR-200의 탑재 무게는?';
  return item.cases[item.featured ?? 0]?.question ?? '';
}
