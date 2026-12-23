---
name: compare-documents
description: Compare two versions of a document on this computer, Word (.docx) or PDF, and save a redline. Use when the person asks to compare or redline two versions of a contract or other document, or asks what changed between them.
---

# Compare two documents

Use the `compare_documents` tool.

1. Find the two files and pass their full paths: the earlier version as `original_path` and the later one as `modified_path`. If it is not clear which version is the earlier one, ask.
2. Leave the options at their defaults unless the person asks otherwise: `output_folder` saves the results somewhere other than beside the later version, `detect_moves: false` shows moved text as a deletion and an insertion, `changed_pages_only: true` leaves the pages with no change out of the redline PDF, and `settings_page: false` leaves out its page of settings.
3. Tell the person where each file the tool names was saved: the redline PDF, and usually the Word document with the changes as tracked changes and the list of changes as JSON. When the tool says the service answered the redline PDF alone, say there is no Word document or list of changes this time, and describe no changes. Otherwise sum up the changes from the list the tool answers. Describe only changes that are in that list.
4. If the tool answers with an error, tell the person what it says and what to change.

The tool sends the two documents to the Alaro Compare service to be compared. Compare only documents the person asked you to compare.
