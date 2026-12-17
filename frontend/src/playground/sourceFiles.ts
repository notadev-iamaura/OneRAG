import type { OriginSpan, Source } from './experiment';
import { workbook, type TableRow } from './workbook';

export const acceptedFiles = '.txt,.md,.csv,.pdf,.xlsx';
type Location = Omit<OriginSpan, 'start' | 'end'>;

function letters(column: number): string {
  let name = '';
  for (; column > 0; column = Math.floor((column-1)/26)) {
    name = String.fromCharCode(65 + (column-1)%26) + name;
  }
  return name;
}

function rowOf(row: number, values: string[]): TableRow {
  return { row, cells: values.map((value, i) => ({column: i+1, value})).filter(c => c.value.trim()) };
}

function csv(text: string): TableRow[] {
  // CSV cells can contain quoted commas, line breaks and doubled quotes.
  const rows: TableRow[] = [];
  let values: string[] = [];
  let value = '', quoted = false, closed = false;
  for (let i = 0; i <= text.length; i++) {
    const c = text[i] ?? '\n';
    if (quoted) {
      if (c !== '"') value += c;
      else if (text[i+1] === '"') { value += '"'; i++; }
      else { quoted = false; closed = true; }
    } else if (c === ',' || c === '\r' || c === '\n') {
      values.push(value);
      value = '';
      closed = false;
      if (c !== ',') {
        rows.push(rowOf(rows.length+1, values));
        if (c === '\r' && text[i+1] === '\n') i++;
        values = [];
      }
    } else if (closed) throw new Error('Unexpected text after quoted field');
    else if (c === '"' && !value) quoted = true;
    else value += c;
  }
  if (quoted) throw new Error('Unclosed field');
  return rows.filter(r => r.cells.length);
}

const clean = (s: string) => s.replace(/[\r\n]+/g, ' ').trim();
const fields = (s: string) => s.trim().replace(/^\||\|$/g, '').split(/(?<!\\)\|/).map(v => v.replaceAll('\\|','|').trim());

export function extracted(name: string) {
  const locations: OriginSpan[] = [];
  let text = '', offset = 0, number = 0;
  function append(line: string, location?: Location, label = '') {
    if (!line.trim()) return;
    if (text) { text += '\n'; offset++; }
    const start = offset + Array.from(label).length;
    offset = start + Array.from(line).length;
    if (offset > 80000) throw new Error('Extracted text is too large');
    text += label + line;
    if (location) locations.push({...location,start,end:offset});
    if (locations.length > 1500) throw new Error('Too many locations');
  }
  function table(rows: TableRow[], page?: number, sheet?: string) {
    const heading = rows[0];
    if (!heading) return;
    const headers = new Map(heading.cells.map(c => [c.column, clean(c.value)]));
    const source = sheet ? {sheet} : {table: ++number, ...(page ? {page} : {})};
    const keyColumn = heading.cells[0]?.column;
    for (const row of rows.slice(1)) {
      const key = row.cells[0]?.column === keyColumn ? clean(row.cells[0]?.value ?? '') : '';
      for (const cell of row.cells) {
        const address = letters(cell.column) + row.row;
        const header = headers.get(cell.column) || letters(cell.column);
        // The address covers only the literal value. Labels are synthesized for retrieval.
        const label = (cell.column !== keyColumn && key ? key+' ' : '') + header + ': ';
        append(clean(cell.value), {...source, cell:address}, label);
      }
    }
  }
  function lines(body: string, page?: number) {
    const list = body.split(/\r?\n/);
    for (let i = 0; i < list.length; i++) {
      const line = list[i]!;
      const sep = fields(list[i+1] ?? '');
      if (line.includes('|') && sep.length >= 2 && sep.every(v => /^:?-{3,}:?$/.test(v))
        && fields(line).length === sep.length && list[i+2]?.includes('|')) {
        const rows = [rowOf(1,fields(line))];
        i++;
        while (list[i+1]?.includes('|')) rows.push(rowOf(rows.length+1,fields(list[++i]!)));
        table(rows,page);
      } else append(line, page ? {page} : undefined);
    }
  }
  return { lines, table, source: (): Source => ({name,text,...(locations.length ? {locations} : {})}) };
}

async function pdf(bytes: ArrayBuffer, result: ReturnType<typeof extracted>) {
  const [lib, worker] = await Promise.all([import('pdfjs-dist'), import('pdfjs-dist/build/pdf.worker.mjs?url')]);
  lib.GlobalWorkerOptions.workerSrc = worker.default;
  const task = lib.getDocument({data: new Uint8Array(bytes), isEvalSupported: false, disableFontFace: true});
  try {
    const doc = await task.promise;
    if (doc.numPages > 100) throw new Error('Too many pages');
    for (let i = 1; i <= doc.numPages; i++) {
      const page = await doc.getPage(i);
      const content = await page.getTextContent();
      let text = '', lastY: number | undefined;
      for (const item of content.items) {
        if (!('str' in item)) continue;
        const y = item.transform[5] as number;
        if (text && !text.endsWith('\n') && lastY !== undefined && Math.abs(lastY-y) > Math.max(2,item.height/2)) text += '\n';
        text += item.str + (item.hasEOL ? '\n' : '');
        if (text.length > 160000) throw new Error('Page too large');
        lastY = y;
      }
      result.lines(text,i);
      page.cleanup();
    }
  } finally {
    await task.destroy();
  }
}

export async function readSource(file: File): Promise<Source> {
  const suffix = file.name.slice(file.name.lastIndexOf('.')).toLowerCase();
  const binary = suffix === '.xlsx' || suffix === '.pdf';
  if (!acceptedFiles.split(',').includes(suffix) || file.size > (binary ? 5242880 : 320000)) {
    throw new Error('Unsupported file');
  }
  const result = extracted(file.name);
  if (suffix === '.pdf') await pdf(await file.arrayBuffer(), result);
  else if (suffix === '.xlsx') {
    for (const {rows, sheet} of await workbook(await file.arrayBuffer())) result.table(rows,undefined,sheet);
  } else {
    const text = (await file.text()).replace(/^\uFEFF/, '');
    if (suffix === '.csv') {
      const rows = csv(text);
      if (rows.length > 1 && rows[0]!.cells.length > 1) result.table(rows);
      else return {name:file.name, text};
    } else if (suffix === '.md') {
      result.lines(text);
      if (!result.source().locations) return {name:file.name, text};
    } else return {name:file.name, text};
  }
  return result.source();
}
