import { expect, it, vi } from 'vitest';
import { sanitizeText } from '../sanitize';

vi.mock('dompurify', () => ({ default: { sanitize: () => null } }));

it('정제된 문서가 없을 때 원문을 노출하지 않는다', () => {
  expect(sanitizeText('private input')).toBe('');
});
