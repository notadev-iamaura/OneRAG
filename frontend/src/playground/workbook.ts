// Only open the workbook, its sheet map, shared strings and visible sheet XML.
// No filesystem extraction, formula evaluation, styles or external relationships.
type Cell = { column: number; value: string };
export type TableRow = { row: number; cells: Cell[] };

const decoder = new TextDecoder('utf-8', { fatal: true });
const limit = 8 * 1024 * 1024;

function requireFormat(condition: unknown): asserts condition {
  if (!condition) throw new Error('Unsupported workbook');
}

// Reject corrupted stored entries too, before parsing any XML.
function checksum(data: Uint8Array) {
  let crc = -1;
  for (const byte of data) {
    crc ^= byte;
    for (let bit = 0; bit < 8; bit++) crc = (crc >>> 1) ^ ((crc & 1) ? 0xedb88320 : 0);
  }
  return ~crc >>> 0;
}

function openArchive(bytes: ArrayBuffer) {
  const view = new DataView(bytes);
  const u16 = (at: number) => view.getUint16(at, true);
  const u32 = (at: number) => view.getUint32(at, true);
  const end = bytes.byteLength - 22;
  requireFormat(end >= 0 && u32(end) === 0x06054b50 && !u16(end+20)
    && !u32(end+4) && u16(end+8) === u16(end+10) && u16(end+10) <= 512);
  const directory = u32(end+16);
  requireFormat(directory + u32(end+12) === end);
  let pos = directory;
  const entries = new Map<string, number>();
  for (let i = 0; i < u16(end+10); i++) {
    requireFormat(u32(pos) === 0x02014b50 && !(u16(pos+8) & 1));
    const name = decoder.decode(new Uint8Array(bytes, pos+46, u16(pos+28)));
    requireFormat(!entries.has(name) && !name.includes('..'));
    entries.set(name, pos);
    pos += 46 + u16(pos+28) + u16(pos+30) + u16(pos+32);
  }
  requireFormat(pos === end);

  let remaining = limit;
  const visited = new Set<string>();
  async function xml(name: string) {
    const offset = entries.get(name);
    requireFormat(offset !== undefined && !visited.has(name));
    visited.add(name);
    const local = u32(offset+42);
    const size = u32(offset+24);
    const packed = u32(offset+20);
    const method = u16(offset+10);
    requireFormat(u32(local) === 0x04034b50 && u16(local+8) === method
      && decoder.decode(new Uint8Array(bytes,local+30,u16(local+26))) === name);
    const start = local+30+u16(local+26)+u16(local+28);
    requireFormat(size <= remaining && start+packed <= directory && (method === 0 || method === 8));
    remaining -= size;
    const input = new Blob([bytes.slice(start,start+packed)]).stream();
    const stream = method === 0 ? input : input.pipeThrough(new DecompressionStream('deflate-raw'));
    const reader = stream.getReader();
    const raw = new Uint8Array(size);
    let used = 0;
    while (true) {
      const part = await reader.read();
      if (part.done) break;
      if (used + part.value.length > size) {
        await reader.cancel();
        throw new Error('Workbook exceeds declared size');
      }
      raw.set(part.value, used);
      used += part.value.length;
    }
    requireFormat(used === size && checksum(raw) === u32(offset+16));
    const text = decoder.decode(raw);
    requireFormat(!/<!DOCTYPE|<!ENTITY|<\?xml-stylesheet/i.test(text));
    const doc = new DOMParser().parseFromString(text, 'application/xml');
    requireFormat(!doc.querySelector('parsererror'));
    return doc;
  }
  return { hasStrings: entries.has('xl/sharedStrings.xml'), xml };
}

function richText(element: Element) {
  return Array.from(element.querySelectorAll('t'), t => t.textContent ?? '').join('');
}

function readRows(doc: Document, strings: string[]): TableRow[] {
  const hidden = new Set<number>();
  let columnBudget = 16384;
  for (const col of doc.querySelectorAll('cols > col[hidden="1"], cols > col[hidden="true"]')) {
    const min = Number(col.getAttribute('min')), max = Number(col.getAttribute('max'));
    requireFormat(min > 0 && max <= 16384 && min <= max && Number.isInteger(min) && Number.isInteger(max));
    columnBudget -= max-min+1;
    requireFormat(columnBudget >= 0);
    for (let n = min; n <= max; n++) hidden.add(n);
  }
  const rows: TableRow[] = [];
  let chars = 0;
  for (const r of doc.querySelectorAll('sheetData > row')) {
    if (['1','true'].includes(r.getAttribute('hidden') ?? '')) continue;
    const row = Number(r.getAttribute('r'));
    requireFormat(Number.isInteger(row) && row > (rows.at(-1)?.row ?? 0) && row <= 1048576);
    const cells: Cell[] = [];
    for (const c of r.querySelectorAll('c')) {
      const match = /^([A-Z]{1,3})([1-9]\d*)$/.exec(c.getAttribute('r') ?? '');
      requireFormat(match && Number(match[2]) === row);
      const column = Array.from(match[1]!).reduce((n,l) => n*26 + l.charCodeAt(0)-64, 0);
      requireFormat(column > (cells.at(-1)?.column ?? 0) && column <= 16384);
      if (hidden.has(column) || c.querySelector('f')) continue;
      const type = c.getAttribute('t');
      const raw = c.querySelector('v')?.textContent ?? '';
      if (type === 'e') continue;
      let value = raw;
      if (type === 's') {
        requireFormat(/^\d+$/.test(raw) && strings[Number(raw)] !== undefined);
        value = strings[Number(raw)]!;
      } else if (type === 'inlineStr') value = richText(c);
      else if (type === 'b') value = raw === '1' ? 'TRUE' : 'FALSE';
      if (!value.trim()) continue;
      chars += value.length;
      requireFormat(chars <= 100000);
      cells.push({ column, value });
    }
    if (cells.length) rows.push({ row, cells });
  }
  return rows;
}

export async function workbook(bytes: ArrayBuffer) {
  const { hasStrings, xml } = openArchive(bytes);
  const book = await xml('xl/workbook.xml');
  const relations = await xml('xl/_rels/workbook.xml.rels');
  const names = new Map<string, string>();
  for (const ref of relations.querySelectorAll('Relationship')) {
    if (ref.hasAttribute('TargetMode') && ref.getAttribute('TargetMode') !== 'Internal') continue;
    const id = ref.getAttribute('Id'), target = ref.getAttribute('Target');
    if (!id || !target || !/^(?:\/xl\/)?worksheets\/[\w.-]+\.xml$/.test(target)) continue;
    requireFormat(!names.has(id));
    names.set(id, target.startsWith('/') ? target.slice(1) : 'xl/'+target);
  }
  const strings = hasStrings ? Array.from((await xml('xl/sharedStrings.xml')).querySelectorAll('si'), richText) : [];
  const result = [];
  for (const sheet of book.querySelectorAll('sheets > sheet')) {
    if ((sheet.getAttribute('state') ?? 'visible') !== 'visible') continue;
    const id = Array.from(sheet.attributes).find(a => a.localName === 'id')?.value;
    const name = sheet.getAttribute('name');
    const file = id && names.get(id);
    requireFormat(name && name.length <= 31 && file && result.length < 32);
    result.push({ sheet: name, rows: readRows(await xml(file), strings) });
  }
  return result;
}
