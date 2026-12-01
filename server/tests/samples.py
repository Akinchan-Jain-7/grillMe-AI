"""Sample documents for tests: a resume (as PDF and DOCX bytes) and a job description."""

import io

import docx

RESUME_TEXT = """Asha Verma
Final-year B.Tech Computer Science student

Skills:
- Python, FastAPI, PostgreSQL, Docker, React, JS, Git, Machine Learning

Projects:
- CampusCart: a FastAPI and PostgreSQL marketplace for students with Redis caching
- FaceAttend: computer vision attendance system with PyTorch and Flask

Experience:
- Backend Intern at Acme Labs, built REST APIs in Python

Education:
- B.Tech in Computer Science, 2026
"""

JD_TEXT = """Backend Engineer (SDE-1)
We are looking for a backend engineer to build scalable APIs.
Requirements: Python, FastAPI, PostgreSQL, Docker, Kubernetes, system design, REST APIs.
Nice to have: Redis, AWS, Kafka.
"""


def make_docx(text: str = RESUME_TEXT) -> bytes:
    document = docx.Document()
    for line in text.splitlines():
        document.add_paragraph(line)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def make_pdf(text: str = RESUME_TEXT) -> bytes:
    """A minimal one-page PDF with real, extractable text (no extra library needed)."""

    def escape(line: str) -> str:
        return line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    lines = " T* ".join(f"({escape(line)}) Tj" for line in text.splitlines())
    stream = f"BT /F1 10 Tf 50 760 Td 12 TL {lines} ET".encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(f"{number} 0 obj\n".encode() + body + b"\nendobj\n")
    xref = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for offset in offsets:
        out.write(f"{offset:010d} 00000 n \n".encode())
    out.write(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    )
    return out.getvalue()
