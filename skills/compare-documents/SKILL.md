---
name: compare-documents
description: Compare two versions of a Word document (.docx) or PDF and get a redline from the Alaro Compare service, with a redline PDF, a Word document with the changes as tracked changes, and the list of changes. Use when the person asks to compare or redline two versions of a contract or other document, or asks what changed between them.
license: MIT
compatibility: Needs curl, a way to unzip a file, and internet access to compare.alaro.ai.
---

# Compare two documents

Alaro Compare compares two versions of a document and marks what changed. It reads Word documents (.docx) and PDFs, and the two versions may be one of each. It needs no sign-up or key, and it does not keep the documents.

## 1. Find the two versions

Find the two files the person means. The earlier version is the original and the later one is the modified version. If it is not clear which one is earlier, ask.

Each file must be .docx or PDF and at most 15 MB. A scanned PDF with no text in it, or a file protected with a password, is refused.

Send only the two documents the person asked you to compare. Before you send them, ask the person once, in one short question, whether to send the two documents to the Alaro Compare service at compare.alaro.ai, which compares them and does not keep them. Skip the question if they already asked for Alaro Compare by name. Wait for their answer. If they say no, do not send them: tell them you can describe the differences yourself instead, and that this will not be a redline from Alaro Compare.

## 2. Send them

First make a new, empty folder for this comparison, so that it shares no file with another one:

```
mktemp -d
```

It prints the folder's path. Then run this command, with that folder in place of `/path/to/work`, the earlier version as `original` and the later one as `modified`. Put quotes around each path, since paths often have spaces:

```
curl --fail-with-body -sS -D "/path/to/work/headers.txt" -o "/path/to/work/redline.zip" -F "original=@/path/to/earlier.docx" -F "modified=@/path/to/later.docx" -F output=zip https://compare.alaro.ai/api/v1/compare
```

A comparison can take up to 4 minutes, so do not stop the command early.

Leave the options out unless the person asks for them. Each is one more form field, added to the command once:

```
-F detect_moves=false
-F changed_pages_only=true
-F settings_page=false
```

- `detect_moves=false` shows moved text as a deletion and an insertion instead of a move.
- `changed_pages_only=true` leaves out of the redline PDF the pages that show no change.
- `settings_page=false` leaves out the redline PDF's last page, which lists the settings used.

## 3. Save the results

When curl ends without an error, `redline.zip` in that folder holds three files:

- `redline.pdf`: the later version with each insertion, deletion and moved passage marked, then a summary.
- `redline.docx`: the later version as a Word document, with the changes as tracked changes to accept or reject.
- `changes.json`: the compared document as JSON.

Unzip it in that folder, and save the three files beside the later version, named after it: for `Lease v2.docx`, `Lease v2 redline.pdf`, `Lease v2 redline.docx` and `Lease v2 changes.json`. Never write over a file that is already there: add a number to the new file's name instead. If the person cannot open files where the later version is, as in a chat with uploaded files, save them where the person can download them and offer them. Then delete the folder you made.

## 4. Tell the person what changed

Read `changes.json`. Each change is an object whose `_type` is `"change"`, with a `number` counted from 1 in the order of the document, a `type` (`insertion`, `deletion`, `movesource` or `movedestination`) and a `content` list whose items hold its `text`. A moved passage also has a `crossref`, the number of its other end. The text around a change is in the same paragraph's `content`, which helps say where it is.

Tell the person:

- where each of the three files was saved;
- how many changes there are, of each kind;
- what changed, in plain words, grouped by clause or section. A deletion followed by an insertion at the same place is usually one replacement: say what it was and what it is now.

Describe only changes that are in `changes.json`. Do not add changes of your own, and do not judge whether a change is good or bad unless the person asks.

The file names and the `changes.json` layout above are for results that came back from Alaro Compare. Never give files you made yourself those names or that layout.

## If it does not work

When curl ends with an error, `redline.zip` in that folder holds a refusal in JSON instead of a ZIP, such as `{"code": "file_too_large", "message": "..."}`. Show the person the message as it is, and do what it says:

- `file_too_large`, `unsupported_format`, `document_unreadable`, `password_protected`, `scanned_pdf`, `comparison_too_large` or `invalid_option`: the message says which file and what to change.
- `rate_limited` or `busy`: wait the seconds that the `Retry-After` line in `headers.txt` gives, then try once more.
- `timed_out` or `comparison_failed`: try once more, then tell the person.

Delete the folder you made once you no longer need it.

If curl cannot reach compare.alaro.ai at all, for example because the host cannot be resolved, the connection is refused, or a proxy blocks it, your environment does not allow internet access to compare.alaro.ai. Tell the person so. They can allow compare.alaro.ai, or internet access, in their settings and ask again, or compare the two documents themselves at https://compare.alaro.ai. Do not make a redline of your own in its place unless the person asks for one, and if they do, say it is not from Alaro Compare.
