from __future__ import annotations

import json
import socket
from pathlib import Path

import pytest
from alaro_compare.comparing import Change, CompareError, Comparison, Options, compare, summary

from .service import CHANGES, REDLINE_PDF, TRACKED_CHANGES, Answer, StandInService, refusal, zip_answer

_MAY = Change(number=1, kind="deletion", text="May")
_JUNE = Change(number=2, kind="insertion", text="June")


class TestCompare:
    def test_sends_both_documents_and_the_options_and_asks_for_the_zip(
        self, service: StandInService, documents: tuple[Path, Path]
    ) -> None:
        original, modified = documents

        compare(original, modified, options=Options(detect_moves=False, changed_pages_only=True), url=service.url)

        [sent] = service.sent
        assert sent.path == "/api/v1/compare"
        assert sent.user_agent.startswith("alaro-compare/")
        assert sent.files == {
            "original": ("lease v1.docx", original.read_bytes()),
            "modified": ("lease v2.pdf", modified.read_bytes()),
        }
        assert sent.fields == {
            "detect_moves": "false",
            "changed_pages_only": "true",
            "settings_page": "true",
            "output": "zip",
        }

    def test_saves_the_three_files_beside_the_modified_document_and_reads_the_changes(
        self, service: StandInService, documents: tuple[Path, Path], tmp_path: Path
    ) -> None:
        comparison = compare(*documents, url=f"{service.url}/")

        assert comparison == Comparison(
            redline_pdf=tmp_path / "lease v2 redline.pdf",
            tracked_changes=tmp_path / "lease v2 redline.docx",
            changes_json=tmp_path / "lease v2 changes.json",
            changes=(_MAY, _JUNE),
        )
        assert comparison.redline_pdf.read_bytes() == REDLINE_PDF
        assert tmp_path.joinpath("lease v2 redline.docx").read_bytes() == TRACKED_CHANGES
        assert json.loads(tmp_path.joinpath("lease v2 changes.json").read_text()) == CHANGES

    def test_saves_in_the_folder_it_is_given_and_makes_it(
        self, service: StandInService, documents: tuple[Path, Path], tmp_path: Path
    ) -> None:
        folder = tmp_path / "redlines" / "lease"

        comparison = compare(*documents, folder=folder, url=service.url)

        assert comparison.redline_pdf == folder / "lease v2 redline.pdf"
        assert sorted(path.name for path in folder.iterdir()) == [
            "lease v2 changes.json",
            "lease v2 redline.docx",
            "lease v2 redline.pdf",
        ]

    def test_never_writes_over_a_file_that_is_there(
        self, service: StandInService, documents: tuple[Path, Path], tmp_path: Path
    ) -> None:
        kept = tmp_path / "lease v2 redline.pdf"
        kept.write_bytes(b"an earlier redline")
        (tmp_path / "lease v2 redline (2).pdf").write_bytes(b"another earlier redline")

        comparison = compare(*documents, url=service.url)

        assert comparison.redline_pdf == tmp_path / "lease v2 redline (3).pdf"
        assert comparison.redline_pdf.read_bytes() == REDLINE_PDF
        assert kept.read_bytes() == b"an earlier redline"

    def test_saves_the_redline_pdf_alone_when_the_service_answers_only_that(
        self, service: StandInService, documents: tuple[Path, Path], tmp_path: Path
    ) -> None:
        service.answer = Answer(media_type="application/pdf", content=REDLINE_PDF)

        comparison = compare(*documents, url=service.url)

        assert comparison == Comparison(
            redline_pdf=tmp_path / "lease v2 redline.pdf", tracked_changes=None, changes_json=None, changes=()
        )
        assert comparison.redline_pdf.read_bytes() == REDLINE_PDF

    def test_raises_the_service_refusal_with_its_code_and_when_to_try_again(
        self, service: StandInService, documents: tuple[Path, Path], tmp_path: Path
    ) -> None:
        message = "Too many comparisons have come from your network in the last 10 minutes, so try again in 2 minutes."
        service.answer = refusal(429, "rate_limited", message, {"Retry-After": "120"})

        with pytest.raises(CompareError) as refused:
            compare(*documents, url=service.url)

        assert (refused.value.message, refused.value.code, refused.value.retry_after_seconds) == (
            message,
            "rate_limited",
            120,
        )
        assert sorted(path.name for path in tmp_path.iterdir()) == ["lease v1.docx", "lease v2.pdf"]

    @pytest.mark.parametrize(
        "answer",
        [
            pytest.param(Answer(status=502, media_type="text/html", content=b"<p>Bad gateway</p>"), id="not-json"),
            pytest.param(Answer(content=zip_answer({"redline.pdf": REDLINE_PDF})), id="zip-without-its-files"),
            pytest.param(Answer(content=b"PK not a zip"), id="not-a-zip"),
            pytest.param(Answer(media_type="text/html", content=b"<p>A page</p>"), id="neither-zip-nor-pdf"),
        ],
    )
    def test_says_what_to_do_when_the_answer_is_not_one_it_reads(
        self, service: StandInService, documents: tuple[Path, Path], answer: Answer
    ) -> None:
        service.answer = answer

        with pytest.raises(CompareError) as refused:
            compare(*documents, url=service.url)

        assert refused.value.message.endswith((", so try again in a moment.", "cannot read."))

    def test_names_a_document_that_is_not_a_file_and_sends_nothing(
        self, service: StandInService, documents: tuple[Path, Path], tmp_path: Path
    ) -> None:
        missing = tmp_path / "lease v0.docx"

        with pytest.raises(CompareError) as refused:
            compare(missing, documents[1], url=service.url)

        assert refused.value.message == f"The original document {missing} is not a file, so check its path."
        assert service.sent == []

    def test_refuses_a_folder_it_cannot_save_in_before_sending_the_documents(
        self, service: StandInService, documents: tuple[Path, Path], tmp_path: Path
    ) -> None:
        not_a_folder = tmp_path / "notes.txt"
        not_a_folder.write_text("A file, not a folder.")

        with pytest.raises(CompareError) as refused:
            compare(*documents, folder=not_a_folder, url=service.url)

        assert refused.value.message.startswith(f"The results cannot be saved in {not_a_folder} (")
        assert refused.value.message.endswith("), so choose another folder.")
        assert service.sent == []

    def test_says_when_the_service_cannot_be_reached(self, documents: tuple[Path, Path]) -> None:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            closed = f"http://127.0.0.1:{probe.getsockname()[1]}"

        with pytest.raises(CompareError) as refused:
            compare(*documents, url=closed)

        assert refused.value.message.startswith(f"Could not reach {closed}: ")

    def test_sends_documents_only_to_a_web_address(self, documents: tuple[Path, Path], tmp_path: Path) -> None:
        with pytest.raises(CompareError) as refused:
            compare(*documents, url=tmp_path.as_uri())

        assert refused.value.message == (
            f"The service address {tmp_path.as_uri()} does not start with https:// or http://, so check it."
        )


class TestSummary:
    def test_says_where_each_file_is_and_lists_the_changes(self, tmp_path: Path) -> None:
        comparison = Comparison(
            redline_pdf=tmp_path / "a redline.pdf",
            tracked_changes=tmp_path / "a redline.docx",
            changes_json=tmp_path / "a changes.json",
            changes=(_MAY, _JUNE, Change(3, "movesource", "Clause 4"), Change(4, "movedestination", "Clause 4")),
        )

        assert summary(comparison) == "\n".join(
            [
                "Saved:",
                f"  {tmp_path / 'a redline.pdf'}",
                f"  {tmp_path / 'a redline.docx'}",
                f"  {tmp_path / 'a changes.json'}",
                "4 changes: 1 insertions, 1 deletions, 1 moved passages.",
                "  1. deletion: May",
                "  2. insertion: June",
                "  3. movesource: Clause 4",
                "  4. movedestination: Clause 4",
            ]
        )

    def test_lists_the_first_changes_in_one_line_each_and_says_where_the_rest_are(self, tmp_path: Path) -> None:
        long_text = "word\n" * 100
        changes = tuple(Change(number, "insertion", long_text) for number in range(1, 4))
        comparison = Comparison(tmp_path / "a.pdf", tmp_path / "a.docx", tmp_path / "a.json", changes)

        lines = summary(comparison, listed=2).splitlines()

        assert lines[-1] == f"  1 more are in {tmp_path / 'a.json'}."
        listed = lines[5:-1]
        assert len(listed) == 2
        assert all(len(line) == len("  1. insertion: ") + 200 and line.endswith("word…") for line in listed)

    def test_says_when_the_service_answered_the_pdf_alone(self, tmp_path: Path) -> None:
        comparison = Comparison(tmp_path / "a.pdf", None, None, ())

        assert summary(comparison).splitlines()[-1] == (
            "The service answered the redline PDF alone, with no Word document or list of changes."
        )
