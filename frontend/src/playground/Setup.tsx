import { useState } from 'react';
import { Plus, RotateCcw } from 'lucide-react';
import { letter, initial, localOnly, presets, request, serverOrigin, savedProfile, type Settings, type Pipeline, type Profile } from './experiment';
import type { Label } from './Results';

type Edit = (i: number, value: Partial<Pipeline>) => void;

export function Selector({ spec, shared, index, edit, t }: {
  spec: Pipeline; shared: boolean; index: number; edit: Edit; t: Label;
}) {
  return <div className="pg-selector">
    <span className="pg-letter">{letter(index)}</span>
    <select disabled={shared} value={spec.search} aria-label={t('검색 방식 ', 'Retrieval ') + letter(index)}
      onChange={e => edit(index, { search: e.target.value as Pipeline['search'] })}>
      <option value="keyword">{t('키워드 검색', 'Keyword search')}</option>
      <option value="korean">{t('한국어 검색', 'Korean expansion')}</option>
    </select>
    <span className="pg-muted">Top K {spec.top_k}</span>
  </div>;
}

interface SessionProps { sessionKey: string; setSessionKey: (value: string) => void }

function ProviderSettings({ t, sessionKey, setSessionKey }: SessionProps & { t: Label }) {
  const [info, setInfo] = useState<Settings | null>(null);
  const [error, setError] = useState(false);
  async function check() {
    setError(false);
    setInfo(null);
    try { setInfo(await request<Settings>('settings', undefined, undefined, sessionKey)); } catch { setError(true); }
  }
  if (localOnly) return <p>{t('입력한 문서에서만 답을 찾습니다. 모델 비교는 전체 서버에서 사용할 수 있습니다.',
    'This mode only searches the supplied text. Use the full server for language models.')}</p>;
  return <>
    <p>{t('기본값 extract는 외부 모델을 호출하지 않습니다. 모델 비교에는 운영 설정의 관리자 키와 서버에 연결된 모델이 필요합니다.',
      'The extract reader uses no external model. For model comparisons, configure an operator key and provider on the server.')}</p>
    <label>{t('이번 화면에서만 사용할 관리자 키', 'Temporary operator key')} · {serverOrigin()}
      <input autoComplete="off" type="password" placeholder={t('비워 두면 기존 운영 설정 사용', 'Leave empty to use operator settings')}
        value={sessionKey} onChange={e => { setSessionKey(e.target.value); setInfo(null); setError(false); }}/>
    </label>
    <button onClick={() => void check()}>{t('서버 설정 확인', 'Check server settings')}</button>
    {error && <p className="pg-error" role="alert">{t('운영 설정의 관리자 키와 서버 주소를 확인하세요.', 'Check operator key and server address.')}</p>}
    {info && <div>
      <p>{t('초기화된 제공자', 'Initialized providers')} · {info.available.join(', ') || '—'}</p>
      <p>{t('보조 작업', 'Auxiliary')} (LLM_PROVIDER) · {info.llm || '—'}</p>
      <p>{t('답변 생성 기본값', 'Generation default')} (GENERATION_PROVIDER) · {info.generation || '—'}</p>
      <p>{t('임베딩', 'Embedding')} · {info.embedding || '—'}</p>
    </div>}
  </>;
}

export function Setup({ profile, update, edit, t, ...session }: SessionProps & {
  profile: Profile; update: (profile: Profile) => void; edit: Edit; t: Label;
}) {
  const { pipelines, fixed_context: fixed } = profile;
  const names: Record<keyof typeof presets, string> = {
    quick: 'Quick Start', support: 'Customer Support', knowledge: 'Enterprise Knowledge',
    policy: 'Policy', korean: 'Korean', private: 'Private',
  };
  const saved = savedProfile();
  return <>
    <section className="pg-card pg-form">
      <label className="pg-flex"><input type="checkbox" checked={fixed} onChange={() => update({ ...profile, fixed_context: !fixed })}/>
        {t('A의 검색 결과를 고정하고 모델만 비교', 'Hold retrieval fixed to A and compare readers')}</label>
      <p>{t('프리셋은 선택한 구성의 모델과 검색 조건을 초기화합니다. Private도 실행 시 현재 서버에 문서를 전송합니다.',
        'Presets reset the reader and retrieval settings. Even Private sends files to this server when run.')}</p>
      <div className="pg-flex">
        {pipelines.length < 3 ?
          <button onClick={() => update({ ...profile, pipelines: [...pipelines, presets.support] })}>
            <Plus size={16}/>{t('구성 C 추가', 'Add C')}</button> :
          <button onClick={() => update({ ...profile, pipelines: pipelines.slice(0, 2) })}>{t('구성 C 제외', 'Remove C')}</button>}
        <button onClick={() => update(initial)}><RotateCcw size={16}/>{t('초기화', 'Reset')}</button>
        <button disabled={!saved || (localOnly && saved.pipelines.some(p => p.model !== 'extract'))}
          onClick={() => saved && update(saved)}>{t('저장한 구성 불러오기', 'Load saved configuration')}</button>
      </div>
    </section>
    <div className="pg-columns">
      {pipelines.map((pipeline, i) => {
        const shared = fixed && i > 0;
        const spec = shared ? pipelines[0] ?? pipeline : pipeline;
        return <section className="pg-card pg-form" key={i}>
          <Selector t={t} index={i} edit={edit} spec={spec} shared={shared}/>
          <label>{t('프리셋', 'Preset')}
            <select value="" disabled={shared} onChange={e => edit(i, presets[e.target.value as keyof typeof presets])}>
              <option value="" disabled>{t('프리셋 적용', 'Apply preset')}</option>
              {Object.entries(names).map(([key,name]) => <option key={key} value={key}>{name}</option>)}
            </select>
          </label>
          <label>{t('모델', 'Reader')} · extract / provider/model
            <input disabled={localOnly} value={pipeline.model} maxLength={100} list="pg-models"
              placeholder="ollama/qwen2.5:3b" onChange={e => edit(i, { model: e.target.value.trim(), usd_per_million: null })}/>
          </label>
          {pipeline.model !== 'extract' && <label>{t('100만 토큰당 평균 단가 (USD)', 'Blended USD per million tokens')}
            <input type="number" min="0" max="100000" step="any" placeholder={t('선택 사항', 'Optional')}
              value={pipeline.usd_per_million ?? ''} onChange={e => edit(i, {usd_per_million: e.target.value ? Number(e.target.value) : null})}/>
          </label>}
          <label>Top K · {spec.top_k}
            <input type="range" min="1" max="8" value={spec.top_k} disabled={shared}
              onChange={e => edit(i, { top_k: Number(e.target.value) })}/>
          </label>
          <label>{t('구절당 최대 글자 수', 'Characters per passage')} · {spec.chunk_size}
            <input type="range" min="80" max="800" step="10" value={spec.chunk_size} disabled={shared}
              onChange={e => edit(i, { chunk_size: Number(e.target.value) })}/>
          </label>
          <label>{t('최소 검색어 일치율', 'Minimum term coverage')} · {Math.round(100 * spec.min_coverage)}%
            <input type="range" min="0" max="1" step="0.05" value={spec.min_coverage} disabled={shared}
              onChange={e => edit(i, { min_coverage: Number(e.target.value) })}/>
          </label>
          {spec.min_coverage < 0.5 && <p className="pg-filter-reason">
            {t('50% 미만에서는 일부 단어가 빠진 항목도 채택할 수 있습니다.', 'Below 50%, field labels may match only part of the question.')}
          </p>}
          <label className="pg-flex"><input type="checkbox" checked={spec.rerank} disabled={shared}
            onChange={e => edit(i, { rerank: e.target.checked })}/>
            {t('검색어 일치율로 재정렬', 'Rerank by term coverage')}</label>
        </section>;
      })}
    </div>
    <datalist id="pg-models">
      {['extract', 'ollama/qwen2.5:3b', 'openai/gpt-4o-mini', 'requesty/openai/gpt-4o-mini', 'openrouter/google/gemini-2.5-flash'].map(id =>
        <option key={id} value={id}/>)}
    </datalist>
    <section className="pg-card pg-form"><ProviderSettings t={t} {...session}/></section>
  </>;
}
