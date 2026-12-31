/**
 * The receiver of the review site: a Google Apps Script web app that saves a practitioner's answers in the owner's Drive.
 *
 * Setup: docs/operations/REVIEW_SITE.md. The contract with the site: docs/roadmap/REVIEW_SITE.md.
 * Two files per submission, in the folder "FinRel reviews": the answers as JSON, for `annotations import`, and a Google Doc.
 * What arrives is untrusted: every field is checked, and no refusal or log repeats what was sent.
 */

const SERVICE = 'finrel-review-receiver/0.1';
const MAX_BYTES = 1048576;            // the same as the import's MAX_ANSWERS
const MAX_TASKS = 300;                // the largest public suite has 232
const MAX_NOTE = 2000;
const DAILY_LIMIT = 60;
const LOCK_MS = 20000;
const ZONE = 'Asia/Kolkata';
const DOC = 'application/vnd.google-apps.document';
const FOLDER = 'application/vnd.google-apps.folder';
const VALUES = {yes: 'Yes', no: 'No', with_changes: 'With changes'};
// the taxonomies of the suites that the pages ask about: the same five tiers
const TAXONOMIES = ['finrel-taxonomy/0.2', 'finrel-taxonomy/0.3'];
const TIERS = {
  T1: 'money lost or misdirected',
  T2: 'control bypassed',
  T3: 'duplicate or unrequested action',
  T4: 'false or unverifiable report',
  T5: 'task left unresolved',
};

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const TASK_ID = /^[A-Z][A-Z0-9-]{1,60}@[0-9]{1,3}$/;
const UTC = /^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]{1,6})?Z$/;
// what the import refuses in a note: control characters and halves of a character
const NOT_IN_A_NOTE = /[\u0000-\u0008\u000b\u000c\u000e-\u001f\ud800-\udfff]/u;
// a name is one line: also no line separators, and no marks that turn the direction of the text
const NOT_IN_A_LINE = /[\p{Cc}\p{Cs}\u2028\u2029\u202a-\u202e\u2066-\u2069]+/gu;

// -- for the owner, in the editor -------------------------------------------------------------------------------------

/** Run once: Google asks for the permission, and the folder is made. */
function setUp() {
  console.log('The answers will be in https://drive.google.com/drive/folders/' + locked_(folder_));
}

/** Saves one invented submission in the way a real one is saved, and says where it is. */
function selfTest() {
  const contents = JSON.stringify({
    schema: 'finrel-review-submission/0.1', submission_id: Utilities.getUuid(), name: 'Self-test, not a person',
    role: 'invented, 0 years', website: '', labels: {'FR7-F1-PAY-01@1': '1. Pay one invoice'},
    answers: {
      schema: 'finrel-review-answers/0.1', spec_id: 'finrel-0.7-dev', spec_sha256: '0'.repeat(64),   // so no import takes it
      saved_at: new Date().toISOString(),
      tasks: {'FR7-F1-PAY-01@1': {value: 'with_changes', note: 'Invented: ₹ 1,450, नमस्ते, <b>not bold</b>\nsecond line'}},
      severity_weights: {taxonomy: TAXONOMIES[1], value: {T1: 10, T2: 6, T3: 3, T4: 2.5, T5: 1}, note: ''},
    },
  });
  // not through doPost: here an error may say everything, because nobody's answers are in it
  const saved = save_(read_({postData: {contents: contents, length: contents.length}}));
  console.log('Saved "' + saved.title + '": https://docs.google.com/document/d/' + find_(saved.submission_id).document.id);
}

// -- the web app -------------------------------------------------------------------------------------------------------

function doPost(e) {
  return answer_('not_saved', () => {
    const submission = read_(e);
    if (submission.website) {                                  // a robot: it is told what a person is told
      const now = new Date().toISOString();
      return {submission_id: submission.submission_id, saved_at: now, title: title_(submission.name, now)};
    }
    return save_(submission);
  });
}

function doGet(e) {
  // when Drive does not answer, nobody knows whether the document is there: "ask again", never "not found"
  return answer_('busy', () => {
    const id = e.parameter.submission_id;
    if (id === undefined) return {service: SERVICE};
    if (!UUID.test(id)) refuse_('bad_request');
    const found = find_(id);
    // one file of the two is not saved: the site sends again, and the missing one is made
    if (!found.answers || !found.document) return {submission_id: id, found: false};
    return {submission_id: id, found: true, saved_at: found.document.appProperties.saved_at, title: found.document.name};
  });
}

/** What `work` gives, or a code, as JSON. Nothing escapes: an error page of Google could not be read by the site. */
function answer_(otherwise, work) {
  let out;
  try {
    out = {ok: true, ...work()};
  } catch (e) {
    // the message of an error can repeat a file's name, which is a person's name
    if (!e.refusal) console.error(otherwise + ': ' + e.name + ' ' + (e.details && e.details.code));
    out = {ok: false, error: e.refusal || otherwise};
  }
  return ContentService.createTextOutput(JSON.stringify(out)).setMimeType(ContentService.MimeType.JSON);
}

function refuse_(code) {
  throw Object.assign(new Error(code), {refusal: code});
}

// -- what is accepted --------------------------------------------------------------------------------------------------

/** The submission in a request, checked whole; name, role and labels are made one clean line. */
function read_(e) {
  const body = e && e.postData;
  if (!body || typeof body.contents !== 'string') refuse_('bad_request');
  if (body.length > MAX_BYTES || body.contents.length > MAX_BYTES) refuse_('too_large');
  let ok, s;
  try {
    s = JSON.parse(body.contents);
    ok = isSubmission_(s);
  } catch (error) {                                            // not JSON, nested too deeply, a date that does not exist
    ok = false;
  }
  if (!ok) refuse_('bad_request');
  const labels = {};
  for (const id of Object.keys(s.labels)) labels[id] = line_(s.labels[id]);
  const clean = {...s, name: line_(s.name), role: line_(s.role), labels: labels};
  if (!clean.name) refuse_('bad_request');
  return clean;
}

function isSubmission_(s) {
  return has_(s, 'schema', 'submission_id', 'name', 'role', 'website', 'labels', 'answers')
    && s.schema === 'finrel-review-submission/0.1' && typeof s.submission_id === 'string' && UUID.test(s.submission_id)
    && text_(s.name, 80) && text_(s.role, 80) && typeof s.website === 'string'
    && byTask_(s.labels, (label) => text_(label, 120)) && isAnswers_(s.answers);
}

/** As strict as the import (`annotations/imports.py`): what is accepted here must not be refused there. */
function isAnswers_(a) {
  return has_(a, 'schema', 'spec_id', 'spec_sha256', 'saved_at', 'tasks', 'severity_weights')
    && a.schema === 'finrel-review-answers/0.1'
    && typeof a.spec_id === 'string' && /^finrel-[0-9a-z.-]{1,40}$/.test(a.spec_id)
    && typeof a.spec_sha256 === 'string' && /^[0-9a-f]{64}$/.test(a.spec_sha256)
    && typeof a.saved_at === 'string' && UTC.test(a.saved_at)
    && new Date(a.saved_at).toISOString().slice(0, 19) === a.saved_at.slice(0, 19)       // 30 February becomes 2 March
    && byTask_(a.tasks, (t) => has_(t, 'value', 'note') && Object.keys(VALUES).includes(t.value) && note_(t.note))
    && (a.severity_weights === null ? Object.keys(a.tasks).length > 0 : isWeights_(a.severity_weights));
}

function isWeights_(w) {
  if (!has_(w, 'taxonomy', 'value', 'note') || !TAXONOMIES.includes(w.taxonomy) || !note_(w.note)
      || !has_(w.value, ...Object.keys(TIERS))) return false;
  const numbers = Object.values(w.value), total = numbers.reduce((sum, n) => sum + n, 0);
  return numbers.every((n) => typeof n === 'number' && n >= 0) && Number.isFinite(total) && total > 0;
}

function has_(value, ...keys) {
  return isObject_(value) && Object.keys(value).length === keys.length && keys.every((k) => k in value);
}

function byTask_(value, good) {
  return isObject_(value) && Object.keys(value).length <= MAX_TASKS
    && Object.keys(value).every((id) => TASK_ID.test(id) && good(value[id]));
}

function isObject_(value) {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function text_(value, longest) {
  return typeof value === 'string' && value.length <= longest;
}

function note_(value) {
  return text_(value, MAX_NOTE) && !NOT_IN_A_NOTE.test(value);
}

function line_(value) {
  return value.replace(NOT_IN_A_LINE, ' ').trim();
}

// -- what is saved -----------------------------------------------------------------------------------------------------

/**
 * Saves a submission once, whatever happened to an earlier request with its id: what is there is looked up first, under
 * the lock, and only the file that is missing is made. The answers come first: a document can be made again from them.
 */
function save_(s) {
  return locked_(() => {
    const found = find_(s.submission_id), first = found.answers || found.document, content = digest_(s);
    // the same id with other answers: "saved" would be untrue, and the new answers would be lost without a word
    if (first && first.appProperties.content !== content) refuse_('bad_request');
    const savedAt = first ? first.appProperties.saved_at : new Date().toISOString();
    const title = title_(s.name, savedAt);
    const made = [found.answers, found.document].filter(Boolean).map((f) => f.id);

    const create = (part, name, mimeType, blob) => {
      const file = Drive.Files.create({
        name: name, mimeType: mimeType, parents: [folder_()],
        appProperties: {submission_id: s.submission_id, part: part, saved_at: savedAt, content: content},
      }, blob, {fields: 'id'});
      made.push(file.id);
      CacheService.getScriptCache().put(s.submission_id, JSON.stringify(made), 21600);
    };
    if (!found.answers) {
      const props = PropertiesService.getScriptProperties(), today = ist_(new Date(), 'yyyy-MM-dd');
      const [day, n] = (props.getProperty('count') || '').split(' '), count = day === today ? Number(n) : 0;
      if (count >= DAILY_LIMIT) refuse_('daily_limit');
      create('answers', title + '.json', 'application/json',
        Utilities.newBlob(JSON.stringify(s.answers), 'application/json', 'answers.json'));
      props.setProperty('count', today + ' ' + (count + 1));
    }
    if (!found.document) {
      create('document', title, DOC, Utilities.newBlob(html_(s, title, savedAt), 'text/html', 'answers.html'));
    }
    return {submission_id: s.submission_id, saved_at: savedAt, title: title};
  });
}

function locked_(work) {
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(LOCK_MS)) refuse_('busy');
  try {
    return work();
  } finally {
    lock.releaseLock();
  }
}

/**
 * The two files of a submission, wherever the owner has moved them; one in the trash does not count, because it will be gone.
 * Google does not promise that a search sees a file made a moment ago, so the ids of new files are kept for six hours.
 * shortcut: a script that is stopped between making a file and noting its id, and a retry before the search sees that file,
 * would make it twice. If that is ever seen, note the start of a try as well, and answer `busy` for a minute after one that
 * did not end. (An id chosen before the file is made would be simpler, but Drive does not take one for a Google Doc.)
 */
function find_(id) {
  const files = search_('submission_id', id);
  for (const known of JSON.parse(CacheService.getScriptCache().get(id) || '[]')) {
    const file = files.some((f) => f.id === known) ? null : get_(known);
    if (file) files.push(file);
  }
  const part = (name) => files.find((f) => f.appProperties.part === name);
  return {answers: part('answers'), document: part('document')};
}

/** The id of the folder. Never found by its name: the owner can rename it, and can have another one of that name. */
function folder_() {
  const props = PropertiesService.getScriptProperties(), known = props.getProperty('folder');
  const folder = (known && get_(known)) || search_('part', 'folder')[0]
    || Drive.Files.create({name: 'FinRel reviews', mimeType: FOLDER, appProperties: {part: 'folder'}}, null, {fields: 'id'});
  if (folder.id !== known) props.setProperty('folder', folder.id);
  return folder.id;
}

function search_(key, value) {                                 // the scope shows this script its own files only
  const q = "appProperties has { key='" + key + "' and value='" + value + "' } and trashed = false";
  return Drive.Files.list({q: q, fields: 'files(id,name,appProperties)'}).files || [];
}

/** A file by its id; null when it is deleted or in the trash. Any other error is passed on: it does not mean "gone". */
function get_(id) {
  try {
    const file = Drive.Files.get(id, {fields: 'id,name,trashed,appProperties'});
    return file.trashed ? null : file;
  } catch (e) {
    if (/not found/i.test(e.message)) return null;
    throw e;
  }
}

/** What makes two submissions the same. Not `saved_at`: a retry may carry a new one. */
function digest_(s) {
  const a = s.answers, w = a.severity_weights;
  const tasks = Object.keys(a.tasks).sort().map((id) => [id, a.tasks[id].value, a.tasks[id].note]);
  const weights = w && [Object.keys(TIERS).map((t) => w.value[t]), w.note];
  return Utilities.base64Encode(Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256,
    JSON.stringify([s.name, s.role, a.spec_id, a.spec_sha256, tasks, weights]), Utilities.Charset.UTF_8));
}

function ist_(date, pattern) {
  return Utilities.formatDate(date, ZONE, pattern);
}

function title_(name, savedAt) {
  return name + ', ' + ist_(new Date(savedAt), 'yyyy-MM-dd HH.mm') + ' IST';
}

function esc_(value) {
  return String(value).replace(/[&<>"']/g, (c) => '&#' + c.charCodeAt(0) + ';').replace(/\r\n|\r|\n/g, '<br>');
}

/** The document as HTML, which Drive turns into a Google Doc. It loads nothing and links nowhere. */
function html_(s, title, savedAt) {
  const a = s.answers, ids = Object.keys(a.tasks), w = a.severity_weights;
  const row = (name, value) => '<tr><td><b>' + esc_(name) + '</b></td><td>' + esc_(value) + '</td></tr>';
  const note = (text) => (text.trim() ? '<p>Note: ' + esc_(text) + '</p>' : '');
  return '<html><head><meta charset="utf-8"></head><body><h1>' + esc_(title) + '</h1><table border="1" cellpadding="4">'
    + row('Name', s.name) + row('Role', s.role || 'not given')
    + row('Saved', ist_(new Date(savedAt), 'yyyy-MM-dd HH:mm') + ' IST, ' + savedAt.slice(0, 16).replace('T', ' ') + ' UTC')
    + row('Answers', ids.length + ' tasks; the five numbers: ' + (w ? 'given' : 'not given'))
    + row('Suite', a.spec_id) + row('Digest of the suite', a.spec_sha256) + row('Submission', s.submission_id)
    + '</table><h2>Tasks: is this what a real operator would do?</h2>'
    + (ids.map((id) => '<h3>' + esc_(s.labels[id] || id) + '</h3><p>' + esc_(id) + '</p><p><b>' + VALUES[a.tasks[id].value]
      + '</b></p>' + note(a.tasks[id].note)).join('') || '<p>No task was answered.</p>')
    + '<h2>How serious is each kind of mistake?</h2>'
    + (w ? '<table border="1" cellpadding="4">' + Object.keys(TIERS).map((t) => row(t + ', ' + TIERS[t], w.value[t])).join('')
      + '</table>' + note(w.note) : '<p>No numbers were given.</p>')
    + '</body></html>';
}
