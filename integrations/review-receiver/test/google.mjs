/**
 * Stand-ins for the parts of Google Apps Script that Code.gs uses, as the documentation describes them, so that it can be
 * tested without Google. They are strict: what the documentation does not promise throws.
 */
import crypto from 'node:crypto';
import fs from 'node:fs';
import vm from 'node:vm';

const CODE = fs.readFileSync(new URL('../Code.gs', import.meta.url), 'utf8');
const ID = 'application/vnd.google-apps.';

export function receiver(now = '2026-12-24T05:15:00Z') {
  const g = {
    now: Date.parse(now), files: [], props: {}, cache: {}, log: [], locked: false,
    searchIsLate: false,                         // the search does not see new files yet
    onCreate: () => {}, onCreated: () => {},     // called with the file before and after it is made; may throw
    onRead: () => {},                            // called before a search and before a file is read; may throw
    onLock: () => true,                          // what happens while a request waits; false: the lock is not given
  };
  const inTrash = (f) => Boolean(f) && (f.trashed || inTrash(g.files.find((x) => x.id === f.parents[0])));
  const mine = (id) => {
    const file = g.files.find((f) => f.id === id && !f.foreign);
    if (!file) throw new Error('API call to drive.files.get failed with error: File not found: ' + id + '.');
    return file;
  };
  const pick = (file, fields) => Object.fromEntries(fields.split(',').map((k) => [k, k === 'trashed' ? inTrash(file) : file[k]]));

  const google = {
    Drive: {Files: {
      create(meta, blob, {fields}) {
        for (const [k, v] of Object.entries(meta.appProperties)) {
          if (Buffer.byteLength(k + v) > 124) throw new Error('appProperties: more than 124 bytes');
        }
        for (const p of meta.parents || []) if (inTrash(mine(p))) throw new Error('the folder is in the trash');
        if (meta.mimeType === ID + 'document' && blob.type !== 'text/html') throw new Error('not converted');
        if ((meta.mimeType === ID + 'folder') !== (blob === null)) throw new Error('content');
        const file = {parents: [], ...structuredClone(meta), id: 'file' + g.files.length, content: blob && blob.data, trashed: false};
        g.onCreate(file);
        g.files.push(file);
        g.onCreated(file);
        return pick(file, fields);
      },
      get(id, {fields}) {
        g.onRead();
        return pick(mine(id), fields);
      },
      list({q, fields}) {
        g.onRead();
        const [, key, value] = q.match(/^appProperties has \{ key='(\w+)' and value='([\w-]+)' \} and trashed = false$/);
        const found = g.files.filter((f) => !f.foreign && !inTrash(f) && f.appProperties[key] === value);
        return {files: g.searchIsLate ? [] : found.map((f) => pick(f, fields.match(/^files\((.*)\)$/)[1]))};
      },
    }},
    LockService: {getScriptLock: () => {
      let has = false;
      return {
        tryLock(ms) {
          if (!(ms > 0)) throw new Error('no time to wait');
          has = g.onLock() && !g.locked;
          g.locked ||= has;
          return has;
        },
        releaseLock() { if (has) g.locked = has = false; },
      };
    }},
    PropertiesService: {getScriptProperties: () => ({
      getProperty: (k) => g.props[k] ?? null,
      setProperty(k, v) { if (typeof v !== 'string') throw new Error('not a string'); g.props[k] = v; },
    })},
    CacheService: {getScriptCache: () => ({
      get: (k) => (g.cache[k] && g.cache[k].until > g.now ? g.cache[k].value : null),
      put(k, value, seconds) {
        if (k.length > 250 || !(seconds >= 1 && seconds <= 21600)) throw new Error('cache');
        g.cache[k] = {value, until: g.now + seconds * 1000};
      },
    })},
    ContentService: {
      MimeType: {JSON: 'application/json'},
      createTextOutput: (text) => ({text, setMimeType(type) { this.type = type; return this; }}),
    },
    Utilities: {
      Charset: {UTF_8: 'utf8'}, DigestAlgorithm: {SHA_256: 'sha256'},
      getUuid: () => crypto.randomUUID(),
      newBlob: (data, type, name) => ({data, type, name}),
      computeDigest: (algorithm, text, charset) => [...new Int8Array(crypto.createHash(algorithm).update(text, charset).digest())],
      base64Encode: (bytes) => Buffer.from(Int8Array.from(bytes)).toString('base64'),
      formatDate(date, timeZone, pattern) {
        const parts = Object.fromEntries(new Intl.DateTimeFormat('en-GB', {timeZone, year: 'numeric', month: '2-digit',
          day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23'}).formatToParts(date).map((p) => [p.type, p.value]));
        const out = pattern.replace('yyyy', parts.year).replace('MM', parts.month).replace('dd', parts.day)
          .replace('HH', parts.hour).replace('mm', parts.minute);
        if (/[A-Za-z]/.test(out)) throw new Error('pattern');
        return out;
      },
    },
    console: {log: (text) => g.log.push(text), error: (text) => g.log.push(text)},
    Date: class extends Date { constructor(...a) { super(...(a.length ? a : [g.now])); } },
  };
  const context = vm.createContext(google);
  vm.runInContext(CODE, context);

  const read = (out) => {
    if (out.type !== 'application/json') throw new Error('not JSON');
    return JSON.parse(out.text);
  };
  g.post = (body) => {
    const contents = typeof body === 'string' ? body : JSON.stringify(body);
    return read(context.doPost({postData: {contents, length: Buffer.byteLength(contents), type: 'text/plain'}, parameter: {}}));
  };
  g.get = (parameter = {}) => read(context.doGet({parameter}));
  g.run = (code) => vm.runInContext(code, context);
  g.part = (part) => g.files.filter((f) => f.appProperties.part === part && !inTrash(f));
  return g;
}
