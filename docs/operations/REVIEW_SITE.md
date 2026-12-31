# Setting up the review site

How the answers of bank practitioners get from the website into your Google Drive. You do this once. **It costs
nothing**: no card, no paid plan, no server. What to ask practitioners, and what may be said about it, is in
[PRACTITIONER_REVIEW.md](PRACTITIONER_REVIEW.md). The decisions are in [the plan](../roadmap/REVIEW_SITE.md).

Until step 3 is done, the site offers "Save a copy" only, and nothing can be sent.

## 1. Make the script

1. Open [script.google.com](https://script.google.com) with the Google account whose Drive should get the answers. Click **New project** and
   name it, for example `FinRel reviews`.
2. In the file `Code.gs`, delete everything and paste the whole of [`Code.gs`](../../integrations/review-receiver/Code.gs).
3. Click the gear (**Project Settings**) and tick **Show "appsscript.json" manifest file in editor**. Go back to the editor (`< >`), open
   `appsscript.json`, delete everything and paste the whole of [`appsscript.json`](../../integrations/review-receiver/appsscript.json).
4. Save. Choose **setUp** in the list of functions at the top, and click **Run**.
5. Google asks for permission. Choose the same account. If it says that it has not verified this app, that is because the script is yours and
   nobody else has looked at it: **Advanced**, then **Go to FinRel reviews**.
6. It should ask for one thing only: to see, edit, create and delete **the specific Google Drive files that you use with this app**. That
   means the files the script makes itself. It cannot see anything else in your Drive. If Google asks for more, stop: step 3 is not done.
7. The log below shows the address of the new folder `FinRel reviews`. You can move or rename that folder.
8. Choose **selfTest** and click **Run**. Open the document whose address the log shows. Check the time, `₹ 1,450`, the word in Hindi, and that
   `<b>not bold</b>` is there as plain text. Then delete both test files.

## 2. Give it an address

1. **Deploy**, **New deployment**, the gear beside "Select type", **Web app**.
2. **Execute as: Me.** **Who has access: Anyone.** Not "Anyone with Google account": then a banker would have to sign in, and the site could not send.
3. **Deploy**, and copy the **Web app** address. It ends in `/exec`. An address that ends in `/dev` works only for you.
4. Open it in a private window. You should see `{"ok":true,"service":"finrel-review-receiver/0.1"}`.

## 3. Connect the site

1. On GitHub: **Settings**, **Secrets and variables**, **Actions**, tab **Variables**, **New repository variable**. The name is
   `REVIEW_RECEIVER_URL`, the value is the `/exec` address. Or: `gh variable set REVIEW_RECEIVER_URL --body "https://script.google.com/macros/s/.../exec"`
2. **Settings**, **Pages**, **Source: GitHub Actions**.
3. **Actions**, **Review site**, **Run workflow** on `main`. Or: `gh workflow run review-site.yml`. The finished run shows the address of the site:
   `https://<account>.github.io/agent-reliability-lab/`.
   The main site takes the same variable at its next deployment, for the review at `https://agent-reliability-lab.pages.dev/review/`.
4. Send one test answer from the site, best from a phone without your Google account. Write `₹` in a note. Both files must be in the folder a
   few seconds later. Then delete them.

After that, every change of the site on `main` is published by itself.

## 4. When answers come in

Each person's answers are two files in `FinRel reviews`: a Google Doc to read, and a `.json` file with the same title for the import. Nobody is
told when something arrives: look into the folder.

Give the person a number. Download the `.json` file to a folder outside git, and import it:

```bash
python -m minilab.finbench annotations import --answers "D:/review/answers.json" --annotator A-007 --role "payments operations, 3 years"
```

The name is only in your Drive, never in the store. Check that the role names nobody. The rest is in
[PRACTITIONER_REVIEW.md](PRACTITIONER_REVIEW.md), section 2.

**You can** move and rename the files, and write in the document. A person's browser can still ask for the title of their own document,
so do not write remarks into a title. If you put one of the two files in the trash and the same answers are sent again, it is made again.

## 5. Later

**A new version of the script, same address:** paste the new files, save, then **Deploy**, **Manage deployments**, the pencil,
**Version: New version**, **Deploy**. "New deployment" would make another address. Do not start a new project: a new one cannot see the
files of the old one.

**The page for `finrel-core-1` needs a new version of the script first.** It asks the five numbers for `finrel-taxonomy/0.3`. A script
deployed before that change refuses every answer that has numbers (`bad_request`). So deploy the new `Code.gs` as above, run `selfTest`,
delete its two files, and only then merge the new page to `main`.

**Stop receiving:** **Deploy**, **Manage deployments**, **Archive**. Then delete the variable (`gh variable delete REVIEW_RECEIVER_URL`) and run
the workflow by hand, and `ci.yml` too, which builds the main site: both then offer "Save a copy" only. The site is online
twice, so taking it away has two parts. On GitHub Pages: **Settings**, **Pages**, the three dots, **Unpublish site**. On the main site: in `frontend/package.json`, take
the review's part (`vite build -c vite.review.config.ts …`) out of `build`, and the links to `/review/` out of the pages, and merge that to `main`. `/review/` then shows the main site's "not found".

**Delete a person's answers everywhere:**
1. In Drive: both files, and then in the trash **Delete forever**. Files in the trash can still be opened for 30 days.
2. The downloaded `.json` file, and copies of it in backups and exports.
3. In the store, with their number: `python -m minilab.finbench annotations withdraw A-007`.

The script keeps no name and no answer of its own. It remembers for six hours which files it made. Google says that it takes about two
months until deleted data is gone from its systems, and up to six months from its backups. What is in the person's own browser, only they
can delete.

## 6. Limits

- **Anybody with the address can send**, under any name. A name in the folder proves nothing: ask the person before you count an answer.
- **60 submissions a day**, counted from midnight in India. A stranger could use them up. Then the site says so, and people can still save a file.
  The number is `DAILY_LIMIT` in `Code.gs`.
- **Google's limits** for a free account are far above that: 250 new documents a day, 30 requests at the same time, 6 minutes for each. Google can
  change them without notice. The files count towards your Drive's storage.
- **What Google sees:** everything that is sent, and the internet address of the sender. The script is not told that address and stores nothing
  about the sender except what they typed. GitHub or Cloudflare sees who opens the site, but not the answers.
- **A bank's network can block** `script.google.com` or `github.io`. Then nothing arrives. The site keeps the answers in the browser and
  offers them as a file, which can be mailed.
- **Two addresses, one folder.** Answers and the memory of what was sent stay with the address where a person began. Somebody who sends without getting an
  answer and then goes on at the other address can arrive twice: compare the names and times before you count.
- **On the main site, the pages share one browser storage.** The project's other pages could read a draft kept there. They are the same project's code and do not.
- **Every build uses the same folder.** Pull request previews are switched off. If you switch them on, a test answer from a preview also lands in your Drive.
- **If sending fails and you want to know why:** run `selfTest` in the editor. It shows Google's own message. For visitors who are not signed in, Google
  shows no log, and the script never writes what somebody sent into one.

## 7. What was tested

**Tested, without Google:** the script runs in Node with stand-ins for Drive and the other services
(`node --test integrations/review-receiver/test/receiver.test.mjs`). That covers good and bad submissions, the same answers sent twice, two at once, a stop at every
point between the files, the daily limit, and the site's own sending code with lost answers. The `.json` file is taken by the real import
(`tests/test_review_receiver.py`).

**Tested with the real Google, 2026-12-24, with invented answers:** steps 1 and 2 as written here. Google asked the owner for permission, and `setUp` and `selfTest`
ran. From outside, without a Google account: a wrong submission was refused; one set of answers was saved in 5 seconds, and sent again it gave the same
time and made no second file. From the built site in Chrome, 390 pixels wide: saved after 7.6 seconds, with no error in the browser; before "Send" it had asked no other
host for anything. Drive showed two files for each of the three tests. The files and the script are open to the owner only.

At both public addresses, on GitHub Pages and on the main site, one invented answer was sent from Chrome, and both files were in the folder.

**Not tested:** a real phone, and a bank's network. The names of buttons can change.
