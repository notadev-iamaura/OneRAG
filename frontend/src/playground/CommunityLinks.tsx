import { ExternalLink } from 'lucide-react';

const repository = 'https://github.com/notadev-iamaura/OneRAG';
const resources = [
  ['프레임워크 비교', 'Framework comparison', 'blob/main/docs/framework-benchmark.md'],
  ['기여 가이드', 'Contribution guide', 'blob/main/docs/community.md'],
  ['반례 제보', 'Report a counterexample', 'issues/new?template=playground_case.yml'],
  ['도입 사례 공유', 'Share a use case', 'issues/new?template=adoption.yml'],
] as const;

// Keep report fragments, uploaded text and local settings out of GitHub URLs.
export function CommunityLinks({ ko }: { ko: boolean }) {
  return <nav className="pg-community" aria-label={ko ? 'OneRAG 커뮤니티' : 'OneRAG community'}>
    <span>GitHub <ExternalLink size={14} aria-hidden="true"/></span>
    {resources.map(([korean, english, path]) =>
      <a key={path} href={`${repository}/${path}${!ko && path.endsWith('.md') ? '#english' : ''}`}
        target="_blank" rel="noopener noreferrer">
        {ko ? korean : english}
      </a>)}
  </nav>;
}
