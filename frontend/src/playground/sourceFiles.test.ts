import { describe, expect, it } from 'vitest';
import { draftQuestions } from './experiment';
import { extracted, readSource } from './sourceFiles';
import { workbook } from './workbook';

const textFile = (name: string, text: string) => ({name, size:text.length, text:async () => text}) as File;

describe('source locations', () => {
  it('counts characters, not UTF-16 units, even for repeated values and quoted commas', async () => {
    const input = '모델,중량,특징\r\n"🤖,01",20 kg,"A""B"\r\n\r\nR-3,20 kg,"두\n줄"';
    const doc = await readSource(textFile('products.csv', input));
    expect(doc.text).toContain('🤖,01 특징: A"B');
    expect(doc.text).toContain('R-3 특징: 두 줄');
    expect(draftQuestions([doc]).map(c => c.question)).not.toContain('모델?');
    const p = doc.locations!.find(x => x.cell === 'B4')!;
    expect(p.table).toBe(1);
    expect(Array.from(doc.text).slice(p.start,p.end).join('')).toBe('20 kg');
    expect(p.start).toBeGreaterThan(doc.text.indexOf('20 kg'));
  });

  it('tracks separate Markdown tables and keeps PDF page numbers through blank pages', () => {
    const result = extracted('book.pdf');
    result.lines('문서 제목', 1);
    result.lines('', 2);
    const table = '| 모델 | 용량 |\n| :--- | ---: |\n| A | 10 kg |';
    result.lines(table+'\n\n문단\n'+table, 3);
    const doc = result.source();
    expect(doc.locations?.[0]?.page).toBe(1);
    expect(doc.locations?.at(-1)).toMatchObject({page:3,table:2,cell:'B2'});
    expect(doc.text).toContain('A 용량: 10 kg');
  });

  it('does not alter plain text and rejects unclosed fields and oversized inputs', async () => {
    const text = '1\r\n\r\n2';
    expect(await readSource(textFile('one.md',text))).toEqual({name:'one.md',text});
    await expect(readSource(textFile('two.csv','a,b\n"unclosed,2'))).rejects.toThrow();
    await expect(readSource(textFile('a.exe','abc'))).rejects.toThrow();
    await expect(readSource({...textFile('large.xlsx',''),size:5242881} as File)).rejects.toThrow();
    await expect(workbook(new ArrayBuffer(12))).rejects.toThrow();
  });

  it('keeps physical worksheet addresses across blank rows and columns', () => {
    const origin = extracted('items.xlsx');
    origin.table([
      {row:3,cells:[{column:2,value:'모델'},{column:27,value:'규격'}]},
      {row:9,cells:[{column:2,value:'MX-12'},{column:27,value:'35 kg'}]},
    ],undefined,'제품');
    expect(origin.source().locations?.at(-1)).toMatchObject({sheet:'제품',cell:'AA9'});
    expect(origin.source().text).toContain('MX-12 규격: 35 kg');
  });
});
