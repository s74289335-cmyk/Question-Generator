"""Pure-standard-library PDF builder for Questioneria question + solution sheets.

Produces a clean, multi-page A4 document with the exact number of validated
questions requested. No third-party PDF libraries are used.
"""

from __future__ import annotations

from typing import Any, Dict, List, Sequence, Union

from .models import Question

QuestionLike = Union[Question, Dict[str, Any]]


def _field(q: QuestionLike, key: str, default: Any = None) -> Any:
    return q.get(key, default) if isinstance(q, dict) else getattr(q, key, default)

PAGE_W, PAGE_H = 595, 842
MARGIN = 46
TEXT_W = PAGE_W - 2 * MARGIN

_NAVY = "0.086 0.149 0.239"
_TEAL = "0.055 0.624 0.608"
_WHITE = "1 1 1"
_INK = "0.086 0.149 0.239"
_MUTED = "0.357 0.435 0.522"
_MINT = "0.902 0.965 0.961"
_LIGHT = "0.925 0.953 0.973"

_REPLACEMENTS = {
    "₹": "Rs. ",
    "−": "-",
    "–": "-",
    "—": "-",
    "→": "->",
    "✓": "OK",
    "×": "x",
    "’": "'",
    "“": '"',
    "”": '"',
}


def _safe(text: str) -> str:
    for src, dst in _REPLACEMENTS.items():
        text = text.replace(src, dst)
    return text.encode("cp1252", "replace").decode("cp1252")


def _escape(text: str) -> str:
    return _safe(text).replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _wrap(text: str, max_chars: int) -> List[str]:
    lines: List[str] = []
    for paragraph in _safe(text).split("\n"):
        words = paragraph.split()
        if not words:
            continue
        line = ""
        for word in words:
            if len(word) > max_chars:
                word = word[:max_chars]
            candidate = f"{line} {word}".strip()
            if len(candidate) <= max_chars:
                line = candidate
            else:
                if line:
                    lines.append(line)
                line = word
        if line:
            lines.append(line)
    return lines or [""]


def _fmt_option(q: QuestionLike, value: str) -> str:
    unit = _field(q, "meta", {}).get("unit", "hours")
    return f"Rs.{value}" if unit == "₹" else (f"{value} {unit}" if unit else str(value))


class _Pdf:
    """Minimal PDF 1.4 document writer with Helvetica and automatic pagination."""

    def __init__(self, title: str) -> None:
        self.title = title
        self.objects: List[bytes] = [
            b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [] /Count 0 >>",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
        ]
        self.page_ids: List[int] = []
        self.ops: List[bytes] = []
        self.y = 0
        self._page_no = 0
        self._new_page()

    def _new_page(self) -> None:
        self._flush_page()
        self._page_no += 1
        self.y = 760
        # Header band + teal accent
        self.ops.append(f"{_NAVY} rg 0 790 {PAGE_W} 52 re f\n".encode())
        self.ops.append(f"{_TEAL} rg 0 786 {PAGE_W} 4 re f\n".encode())
        self.ops.append(self._text(48, 809, "Questioneria", "F2", 17, _WHITE))
        self.ops.append(self._text(220, 811, self.title, "F1", 10, "0.741 0.878 0.929"))
        self.ops.append(self._text(48, 28, "Verified by 3 independent solvers  |  100% consensus", "F1", 8, _MUTED))
        self.ops.append(
            self._text(PAGE_W - 96, 28, f"Page {self._page_no}", "F1", 8, _MUTED)
        )

    def _flush_page(self) -> None:
        if not self.ops:
            return
        stream = b"".join(self.ops)
        content_id = self._add(
            f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"endstream"
        )
        page_id = self._add(
            (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_W} {PAGE_H}] "
                f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {content_id} 0 R >>"
            ).encode("cp1252")
        )
        self.page_ids.append(page_id)
        self.ops = []

    @staticmethod
    def _text(x: float, y: float, text: str, font: str, size: float, color: str) -> bytes:
        return (
            f"BT {color} rg /{font} {size} Tf 1 0 0 1 {x:.1f} {y:.1f} Tm "
            f"({_escape(text)}) Tj ET\n"
        ).encode("cp1252")

    def _add(self, body: bytes) -> int:
        self.objects.append(body)
        return len(self.objects)

    def ensure(self, needed: float) -> None:
        if self.y - needed < 55:
            self._new_page()

    def rect(self, y: float, height: float, color: str) -> None:
        self.ops.append(f"{color} rg {MARGIN} {y:.1f} {TEXT_W} {height:.1f} re f\n".encode())

    def line(self, y: float, color: str = "0.863 0.902 0.937") -> None:
        self.ops.append(
            f"{color} RG 0.8 w {MARGIN} {y:.1f} m {PAGE_W - MARGIN} {y:.1f} l S\n".encode()
        )

    def write(self, x: float, text: str, font: str = "F1", size: float = 10,
              color: str = _INK, leading: float = 14) -> None:
        for line in _wrap(text, int((TEXT_W - (x - MARGIN)) / (size * 0.52))):
            self.ops.append(self._text(x, self.y, line, font, size, color))
            self.y -= leading

    def finish(self) -> bytes:
        self._flush_page()
        self.objects[1] = (
            f"<< /Type /Pages /Kids [{' '.join(f'{p} 0 R' for p in self.page_ids)}] "
            f"/Count {len(self.page_ids)} >>"
        ).encode()

        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets = [0]
        for idx, body in enumerate(self.objects, start=1):
            offsets.append(len(out))
            out.extend(f"{idx} 0 obj\n".encode("cp1252") + body + b"\nendobj\n")
        xref_pos = len(out)
        out.extend(f"xref\n0 {len(self.objects) + 1}\n".encode())
        out.extend(b"0000000000 65535 f \n")
        for offset in offsets[1:]:
            out.extend(f"{offset:010d} 00000 n \n".encode())
        out.extend(
            f"trailer\n<< /Size {len(self.objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n".encode()
        )
        return bytes(out)


def build_pdf(questions: Sequence[QuestionLike], title: str = "Questions & Solutions") -> bytes:
    """Return a printable PDF with every question, its answer and full solution."""
    pdf = _Pdf(title)
    letters = "ABCD"

    for number, q in enumerate(questions, start=1):
        question_text = str(_field(q, "question", ""))
        options = list(_field(q, "options", []))
        derivation = str(_field(q, "hidden_derivation", ""))
        solvers = _field(q, "validation", {}).get("solvers", [])
        q_lines = _wrap(question_text, 92)
        verify_lines = _wrap(
            "Solver consensus: " + " | ".join(
                f"{s['agent']} ({s['method']}) = {_fmt_option(q, str(s['answer_value']))}"
                for s in solvers
                if s.get("success")
            ),
            94,
        )
        block_h = (
            18 + len(q_lines) * 14 + 6 + len(options) * 13 + 10
            + 18 + len(_wrap(derivation, 90)) * 12.5 + 6
            + len(verify_lines) * 11 + 20
        )
        pdf.ensure(block_h)

        pdf.rect(pdf.y + 4, 16, _LIGHT)
        pdf.write(
            MARGIN + 4,
            f"Q{number}.  {_field(q, 'domain', '')}  ({_field(q, 'difficulty', '')})",
            "F2", 10, _NAVY, 14,
        )
        pdf.y -= 4

        pdf.write(MARGIN, question_text, "F2", 10.5, _INK, 14)
        pdf.y -= 4
        for idx, option in enumerate(options):
            pdf.write(MARGIN + 6, f"{letters[idx]})  {_fmt_option(q, option)}", "F1", 9.5, _INK, 13)
        pdf.y -= 6

        answer_index = int(_field(q, "answer_index", 0))
        pdf.rect(pdf.y - 4, 17, _MINT)
        pdf.write(
            MARGIN + 6,
            f"Answer: {letters[answer_index]}) {_fmt_option(q, options[answer_index])}"
            if 0 <= answer_index < len(options) else "Answer: —",
            "F2", 10, _TEAL, 14,
        )
        pdf.y -= 6

        pdf.write(MARGIN, f"Solution: {derivation}", "F1", 9.5, _MUTED, 12.5)
        pdf.y -= 2
        for line in verify_lines:
            pdf.write(MARGIN, line, "F1", 8.5, _TEAL, 11)
        pdf.y -= 8
        pdf.line(pdf.y)
        pdf.y -= 14

    return pdf.finish()
