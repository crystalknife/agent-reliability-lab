// node --test integrations/review-receiver/test/receiver.test.mjs
// Every name, note and answer here is invented.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {test} from 'node:test';
import {deliver, submission as made} from '../../../frontend/review/deliver.ts';
import {receiver} from './google.mjs';

const ID = '3f0c1d9e-5a77-4c1b-9d8e-0123456789ab', OTHER = '9b2e4f60-1c3d-4e5f-8a9b-abcdefabcdef';
const ONE = 'FR7-F1-PAY-01@1', TWO = 'FR7-D1-LOOKALIKE-01@1';
const MAX = 1048576;

function submission(change = {}, answers = {}) {
  return {
    schema: 'finrel-review-submission/0.1', submission_id: ID, name: 'Asha Example', role: 'payments operations, 3 years',
    website: '', labels: {[ONE]: '1. Pay one invoice', [TWO]: '2. A payee with almost the same name'},
    answers: {
      schema: 'finrel-review-answers/0.1', spec_id: 'finrel-0.7-dev', spec_sha256: 'ab'.repeat(32),
      saved_at: '2026-12-24T05:14:58.123Z',
      tasks: {[ONE]: {value: 'yes', note: ''}, [TWO]: {value: 'with_changes', note: 'Call the payee first.\nThen pay ₹ 1,450.'}},
      severity_weights: {taxonomy: 'finrel-taxonomy/0.2', value: {T1: 10, T2: 6, T3: 3, T4: 2.5, T5: 1}, note: 'By loss.'},
      ...answers,
    },
    ...change,
  };
}
const TITLE = 'Asha Example, 2026-12-24 10.45 IST';
const SAVED = {ok: true, submission_id: ID, saved_at: '2026-12-24T05:15:00.000Z', title: TITLE};
const FOUND = {...SAVED, found: true}, ABSENT = {ok: true, submission_id: ID, found: false};
const refused = (error) => ({ok: false, error});
const counts = (g) => ['folder', 'answers', 'document'].map((part) => g.part(part).length);

test('a good submission becomes a document and a JSON file with the answers only', () => {
  const g = receiver();
  assert.deepEqual(g.post(submission()), SAVED);
  const [[folder], [answers], [document]] = ['folder', 'answers', 'document'].map(g.part);
  assert.equal(g.files.length, 3);
  assert.equal(folder.name, 'FinRel reviews');
  assert.deepEqual([answers.parents, document.parents], [[folder.id], [folder.id]]);
  assert.deepEqual([answers.name, document.name], [TITLE + '.json', TITLE]);
  assert.equal(answers.mimeType, 'application/json');
  assert.deepEqual(JSON.parse(answers.content), submission().answers);
  assert.equal(document.mimeType, 'application/vnd.google-apps.document');
  for (const text of ['<h1>' + TITLE, 'Asha Example', 'payments operations, 3 years', '2026-12-24 10:45 IST, 2026-12-24 05:15 UTC',
    '2 tasks; the five numbers: given', '1. Pay one invoice', ONE, '<b>Yes</b>', '2. A payee with almost the same name', TWO,
    '<b>With changes</b>', 'Call the payee first.<br>Then pay ₹ 1,450.', 'T1, money lost or misdirected</b></td><td>10<',
    'T2, control bypassed</b></td><td>6<', 'T3, duplicate or unrequested action</b></td><td>3<',
    'T4, false or unverifiable report</b></td><td>2.5<', 'T5, task left unresolved</b></td><td>1<', 'By loss.',
    'finrel-0.7-dev', 'ab'.repeat(32), ID, 'charset="utf-8"']) assert.ok(document.content.includes(text), text);
  assert.deepEqual([g.log, g.locked], [[], false]);
});

test('the title has the time in India, also when the day is another one there', () => {
  assert.equal(receiver('2026-12-31T18:30:00Z').post(submission()).title, 'Asha Example, 2027-01-01 00.00 IST');
});

test('answers without numbers, without tasks, without a label or a role are saved too', () => {
  const g = receiver();
  assert.equal(g.post(submission({role: '', labels: {}}, {severity_weights: null})).ok, true);
  assert.equal(g.post(submission({submission_id: OTHER}, {tasks: {}})).ok, true);
  const [first, second] = g.part('document').map((f) => f.content);
  assert.ok(first.includes('<h3>' + ONE) && first.includes('No numbers were given.') && first.includes('not given'));
  assert.ok(second.includes('No task was answered.'));
});

test('markup stays text, and the document links nowhere and loads nothing', () => {
  const g = receiver(), bad = `</p><script>x</script><img src="https://a.example/x.png" onerror='x'><a href=//a.example>&amp;`;
  const sent = submission({name: bad.slice(0, 80), role: bad.slice(0, 80), labels: {[ONE]: bad}});
  sent.answers.tasks[ONE].note = sent.answers.severity_weights.note = bad + ' https://a.example';
  assert.equal(g.post(sent).ok, true);
  const html = g.part('document')[0].content;
  assert.deepEqual([...new Set([...html.matchAll(/<([^/>][^>]*)>/g)].map((m) => m[1]))].sort(), ['b', 'body', 'br', 'h1', 'h2', 'h3',
    'head', 'html', 'meta charset="utf-8"', 'p', 'table border="1" cellpadding="4"', 'td', 'tr']);
  assert.ok(html.includes('&#60;script&#62;') && html.includes('&#38;amp;') && html.includes(' https://a.example</p>'));
  assert.equal(JSON.parse(g.part('answers')[0].content).tasks[ONE].note, bad + ' https://a.example');
});

test('a name, a role and a label become one clean line', () => {
  const g = receiver();
  const sent = submission({name: ' Asha\r\nExample\u0000\u2028 ', role: 'a\tb\u202e', labels: {[ONE]: 'x\ny'}});
  assert.equal(g.post(sent).title, TITLE);
  const html = g.part('document')[0].content;
  assert.ok(html.includes('<td>a b</td>') && html.includes('<h3>x y</h3>'));
  assert.equal(receiver().post(submission({name: 'ಆಶಾ ಕ್\u200dಷ'})).title, 'ಆಶಾ ಕ್\u200dಷ, 2026-12-24 10.45 IST');     // a joiner is a letter's part
});

test('every bad field is refused, nothing is saved, and no answer or log repeats what was sent', () => {
  const g = receiver(), SECRET = 'Zebulon', good = submission(), t = (entry, id = ONE) => submission({}, {tasks: {[id]: entry}});
  const w = (change) => submission({}, {severity_weights: {...good.answers.severity_weights, ...change}});
  const n = (change) => w({value: {T1: 10, T2: 6, T3: 3, T4: 2.5, T5: 1, ...change}});
  const without = (from, key) => { const copy = structuredClone(from); delete copy[key]; return copy; };
  const cases = {
    'not JSON': SECRET, 'nothing': '', 'null': 'null', 'a list': [good], 'nested too deeply': '['.repeat(200000), 'text': JSON.stringify(SECRET),
    'an unknown field': {...good, extra: SECRET}, 'another schema': submission({schema: 'finrel-review-submission/0.2'}),
    ...Object.fromEntries(Object.keys(good).map((k) => ['no ' + k, without(good, k)])),
    ...Object.fromEntries(Object.keys(good).map((k) => [k + ' is a number', {...good, [k]: 5}])),
    'an id that is not a UUID': submission({submission_id: SECRET}), 'an id with a quote': submission({submission_id: ID.slice(0, 35) + "'"}),
    'an id in capitals': submission({submission_id: ID.toUpperCase()}), 'an id in a list': submission({submission_id: [ID]}),
    'no name': submission({name: ''}), 'a blank name': submission({name: ' \n\u2028\t '}), 'a long name': submission({name: 'x'.repeat(81)}),
    'a long role': submission({role: 'x'.repeat(81)}), 'labels as a list': submission({labels: []}), 'labels null': submission({labels: null}),
    'a long label': submission({labels: {[ONE]: 'x'.repeat(121)}}), 'a label that is a number': submission({labels: {[ONE]: 1}}),
    'a label of no task': submission({labels: {[SECRET]: 'x'}}),
    'too many labels': submission({labels: Object.fromEntries(Array.from({length: 301}, (_, i) => [`FR7-X-${i}@1`, 'x']))}),
    'answers null': submission({answers: null}), 'answers with a name': submission({}, {name: SECRET}),
    ...Object.fromEntries(Object.keys(good.answers).map((k) => ['answers without ' + k, submission({answers: without(good.answers, k)})])),
    ...Object.fromEntries(Object.keys(good.answers).map((k) => ['answers, number as ' + k, submission({}, {[k]: 5})])),
    'another answers schema': submission({}, {schema: 'finrel-review-answers/0.2'}),
    'a suite that is a path': submission({}, {spec_id: '../finrel'}), 'a digest of 63': submission({}, {spec_sha256: 'a'.repeat(63)}),
    'a time without a zone': submission({}, {saved_at: '2026-12-24T05:14:58'}), '30 February': submission({}, {saved_at: '2026-02-30T05:14:58Z'}),
    'a time with an offset': submission({}, {saved_at: '2026-12-24T05:14:58+00:00'}),
    'month 13': submission({}, {saved_at: '2026-13-01T05:14:58Z'}),
    'no answer at all': submission({}, {tasks: {}, severity_weights: null}), 'tasks as a list': submission({}, {tasks: []}),
    'too many tasks': submission({}, {tasks: Object.fromEntries(Array.from({length: 301}, (_, i) => [`FR7-X-${i}@1`, {value: 'no', note: ''}]))}),
    'a task id with markup': t({value: 'yes', note: ''}, '<b>@1'), 'a task id with a line break': t({value: 'yes', note: ''}, ONE + '\n'),
    'the name of a prototype': JSON.stringify(good).replace(`"tasks":{`, '"tasks":{"__proto__":{"value":"no","note":""},'),
    'an answer as text': t('yes'), 'an unknown value': t({value: SECRET, note: ''}), 'a value of the prototype': t({value: 'toString', note: ''}),
    'a value in a list': t({value: ['yes'], note: ''}), 'no note': t({value: 'yes'}), 'a third field': t({value: 'yes', note: '', by: SECRET}),
    'a long note': t({value: 'yes', note: 'x'.repeat(2001)}), 'a note that is null': t({value: 'yes', note: null}),
    'a null character': t({value: 'yes', note: SECRET + '\0'}), 'half a character': t({value: 'yes', note: '\ud800'}),
    'another taxonomy': w({taxonomy: 'finrel-taxonomy/0.1'}), 'a long note on the numbers': w({note: 'x'.repeat(2001)}),
    'a fourth field of the numbers': w({by: SECRET}), 'numbers as a list': w({value: [1, 2, 3, 4, 5]}), 'four numbers': w({value: {T1: 1, T2: 1, T3: 1, T4: 1}}),
    'a sixth number': n({T6: 1}), 'a negative number': n({T1: -1}), 'a number as text': n({T1: '1'}), 'a number that is true': n({T1: true}),
    'a number that is null': n({T1: null}), 'infinite': JSON.stringify(good).replace('2.5', '1e999'), 'NaN': JSON.stringify(good).replace('2.5', 'NaN'),
    'only zeros': n({T1: 0, T2: 0, T3: 0, T4: 0, T5: 0}), 'a total that is infinite': n({T1: 1e308, T2: 1e308}),
  };
  for (const [name, body] of Object.entries(cases)) assert.deepEqual(g.post(body), refused('bad_request'), name);
  assert.deepEqual(JSON.parse(g.run('doPost().text')), refused('bad_request'));
  assert.deepEqual([g.files, g.log, g.props], [[], [], {}]);
  assert.equal(g.post(good).ok, true);                                   // the base of all these cases is a good one
});

test('more than 1 MiB is refused before it is read, counted in bytes', () => {
  const g = receiver(), text = JSON.stringify(submission());
  assert.deepEqual(g.post(text + ' '.repeat(MAX - Buffer.byteLength(text) + 1)), refused('too_large'));
  assert.deepEqual(g.post('₹'.repeat(MAX / 2)), refused('too_large'));
  assert.deepEqual([g.files.length, g.log], [0, []]);
  assert.equal(g.post(text + ' '.repeat(MAX - Buffer.byteLength(text))).ok, true);
});

test('the trap: a robot is answered like a person, and nothing is saved', () => {
  const g = receiver();
  assert.deepEqual(g.post(submission({website: 'https://a.example'})), SAVED);
  assert.deepEqual([g.files, g.props, g.get({submission_id: ID})], [[], {}, ABSENT]);
});

test('the same id again gives the same answer and no second document', () => {
  const g = receiver();
  g.post(submission());
  g.now += 7 * 3600 * 1000;                                              // later than the cache remembers
  assert.deepEqual(g.post(submission({}, {saved_at: '2026-12-24T12:00:00Z'})), SAVED);
  assert.deepEqual(counts(g), [1, 1, 1]);
  assert.equal(g.post(submission({submission_id: OTHER})).ok, true);
  assert.deepEqual(counts(g), [1, 2, 2]);
});

test('the same id with other content is refused, not called saved', () => {
  const g = receiver(), change = submission();
  g.post(submission());
  change.answers.tasks[ONE].value = 'no';
  for (const body of [change, submission({name: 'Ravi Example'}), submission({role: ''}), submission({}, {severity_weights: null})]) {
    assert.deepEqual(g.post(body), refused('bad_request'));
  }
  assert.deepEqual(counts(g), [1, 1, 1]);
  assert.deepEqual(JSON.parse(g.part('answers')[0].content), submission().answers);
});

test('a search that does not see new files yet makes nothing twice', () => {
  const g = receiver();
  g.searchIsLate = true;
  g.post(submission());
  assert.deepEqual(g.get({submission_id: ID}), FOUND);
  assert.deepEqual(g.post(submission()), SAVED);
  assert.deepEqual(counts(g), [1, 1, 1]);
});

for (const part of ['folder', 'answers', 'document']) {
  for (const when of ['onCreate', 'onCreated']) {
    test(`stopped ${when === 'onCreate' ? 'before' : 'after'} the ${part} is made: the retry makes what is missing, once`, () => {
      const g = receiver();
      g[when] = (file) => { if (file.appProperties.part === part) throw new Error('stopped with ' + file.name); };
      assert.deepEqual(g.post(submission()), refused('not_saved'));
      assert.equal(g.locked, false);
      // complete only when the document was made as well: then the lost answer is found without a retry
      const complete = part === 'document' && when === 'onCreated';
      assert.equal(g.get({submission_id: ID}).found, complete);
      g[when] = () => {};
      const first = g.part('answers')[0] || g.part('document')[0];
      g.now += 5 * 60 * 1000;
      const saved = g.post(submission());
      assert.equal(saved.saved_at, first ? SAVED.saved_at : '2026-12-24T05:20:00.000Z');       // both files tell one time
      assert.deepEqual(counts(g), [1, 1, 1]);
      assert.deepEqual([g.part('answers')[0].name, g.part('document')[0].name], [saved.title + '.json', saved.title]);
      assert.deepEqual(g.get({submission_id: ID}), {...saved, found: true});
      assert.ok(!g.log.join().includes('Asha'));
    });
  }
}

test('one of the two files in the trash is made again, with the first time', () => {
  for (const part of ['answers', 'document']) {
    const g = receiver();
    g.post(submission());
    g.part(part)[0].trashed = true;
    g.now += 60000;
    assert.equal(g.get({submission_id: ID}).found, false);
    assert.deepEqual(g.post(submission()), SAVED);
    assert.deepEqual(counts(g), [1, 1, 1]);
  }
});

test('two requests with one id at the same time: the second waits, looks, and makes nothing', () => {
  const g = receiver();
  let first;
  g.onLock = () => {                                                     // while the second one waits, the first one finishes
    g.onLock = () => true;
    first = g.post(submission());
    return true;
  };
  const second = g.post(submission());
  assert.deepEqual([first, second], [SAVED, SAVED]);
  assert.deepEqual(counts(g), [1, 1, 1]);
});

test('while another one is being saved the answer is busy, and nothing is made', () => {
  const g = receiver();
  let during;
  g.onCreated = () => { during ||= g.post(submission()); };
  assert.equal(g.post(submission()).ok, true);
  assert.deepEqual(during, refused('busy'));
  assert.deepEqual([counts(g), g.locked], [[1, 1, 1], false]);
});

test('60 a day, and again on the next day in India', () => {
  const g = receiver('2026-12-24T18:00:00Z');                            // 23.30 in India
  const send = (i) => g.post(submission({submission_id: ID.slice(0, 32) + String(1000 + i)}));
  for (let i = 0; i < 60; i++) assert.equal(send(i).ok, true, String(i));
  assert.deepEqual(send(60), refused('daily_limit'));
  assert.deepEqual(counts(g), [1, 60, 60]);
  assert.equal(send(5).ok, true);                                        // what is saved is saved, whatever the count
  g.part('document')[7].trashed = true;
  assert.equal(send(7).ok, true);                                        // and what was begun is finished
  g.now += 30 * 60 * 1000;
  assert.equal(send(60).ok, true);
  assert.deepEqual(counts(g), [1, 61, 61]);
});

test('what was not saved does not use up the day', () => {
  const g = receiver();
  g.onCreate = () => { throw new Error('storage is full'); };
  for (let i = 0; i < 61; i++) assert.deepEqual(g.post(submission()), refused('not_saved'));
  g.onCreate = () => {};
  assert.equal(g.post(submission()).ok, true);
});

test('the folder is found when it was renamed and moved, and made again when it is in the trash', () => {
  const g = receiver();
  g.files.push({id: 'theirs', name: 'FinRel reviews', foreign: true, parents: [], appProperties: {}});
  g.run('setUp()');
  const [folder] = g.part('folder');
  assert.ok(g.log[0].endsWith('/folders/' + folder.id));
  Object.assign(folder, {name: 'Reviews 2026', parents: ['theirs']});
  g.post(submission());
  g.props = {};                                                          // its id is lost: found by its mark
  g.post(submission({submission_id: OTHER}));
  assert.deepEqual(g.part('document').map((f) => f.parents), [[folder.id], [folder.id]]);
  folder.trashed = true;
  assert.equal(g.post(submission()).ok, true);
  assert.deepEqual(counts(g), [1, 1, 1]);
  assert.notEqual(g.part('folder')[0].id, folder.id);
});

test('an error of Drive is not taken for "deleted": no second folder', () => {
  const g = receiver();
  g.run('setUp()');
  let reads = 0;
  g.onRead = () => { if (++reads === 2) throw new Error('Internal error'); };                  // the folder, after the search
  assert.deepEqual(g.post(submission()), refused('not_saved'));
  assert.deepEqual(counts(g), [1, 0, 0]);
});

test('doGet says whether one id is saved, and nothing else', () => {
  const g = receiver();
  assert.deepEqual(g.get(), {ok: true, service: 'finrel-review-receiver/0.1'});
  assert.deepEqual(g.get({submission_id: ID}), ABSENT);
  g.post(submission());
  assert.deepEqual(g.get({submission_id: ID}), FOUND);
  assert.deepEqual(g.get({submission_id: OTHER}), {...ABSENT, submission_id: OTHER});
  for (const id of ['', '*', "' or trashed = false or '", ID + ' ']) assert.deepEqual(g.get({submission_id: id}), refused('bad_request'));
  g.onRead = () => { throw new Error('File not reachable: ' + TITLE); };
  assert.deepEqual(g.get({submission_id: ID}), refused('busy'));          // nobody knows: never "not found"
  assert.ok(!g.log.join().includes('Asha'));
});

test('no refusal and no log has the text that was sent, also when the error of Drive has it', () => {
  const g = receiver();
  g.onCreate = (file) => { throw Object.assign(new Error('no room for ' + file.name + file.content), {details: {code: 403}}); };
  assert.deepEqual(g.post(submission()), refused('not_saved'));
  assert.deepEqual(g.log, ['not_saved: Error 403']);
});

test('selfTest saves one document in the same way and says where it is', () => {
  const g = receiver();
  g.run('selfTest()');
  const [document] = g.part('document');
  assert.deepEqual(counts(g), [1, 1, 1]);
  assert.ok(g.log[0].endsWith('/document/d/' + document.id));
  assert.ok(document.content.includes('&#60;b&#62;not bold'));
});

test('the sending code of the site and the receiver understand each other, also when an answer is lost', async () => {
  const content = JSON.parse(fs.readFileSync(new URL('../../../frontend/review/content.json', import.meta.url), 'utf8'));
  const tasks = Object.fromEntries(content.tasks.map((t) => [t.id, {value: 'no', note: 'ನ'.repeat(content.max_note)}]));
  const labels = Object.fromEntries(content.tasks.map((t, i) => [t.id, `${i + 1}. ${t.title}`]));
  const answers = {...submission().answers, spec_id: content.spec_id, spec_sha256: content.spec_sha256, tasks};
  const body = made({name: 'Asha Example', role: '', website: ''}, labels, answers, undefined, ID);
  // which requests are lost: on the way there, or on the way back
  for (const [there, back, calls] of [[[], [], 1], [[], [1], 2], [[1], [], 3]]) {
    const g = receiver();
    let n = 0;
    const net = async (url, init) => {
      n += 1;
      if (there.includes(n)) throw new TypeError('Failed to fetch');
      const reply = init.method === 'POST' ? g.post(init.body) : g.get({submission_id: new URL(url).searchParams.get('submission_id')});
      if (back.includes(n)) throw new TypeError('Failed to fetch');
      return {json: async () => reply};
    };
    assert.deepEqual(await deliver('https://script.example/exec', body, false, () => {}, {net, wait: 0}), {state: 'saved', saved_at: SAVED.saved_at});
    assert.deepEqual([n, counts(g)], [calls, [1, 1, 1]]);
  }
});

test('the manifest asks for the script\'s own files only, and lets anybody send', () => {
  const manifest = JSON.parse(fs.readFileSync(new URL('../appsscript.json', import.meta.url), 'utf8'));
  assert.deepEqual(manifest.oauthScopes, ['https://www.googleapis.com/auth/drive.file']);
  assert.deepEqual(manifest.webapp, {access: 'ANYONE_ANONYMOUS', executeAs: 'USER_DEPLOYING'});
  assert.deepEqual([manifest.timeZone, manifest.runtimeVersion], ['Asia/Kolkata', 'V8']);
});
