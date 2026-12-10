
import io
import re
import csv
import json
import hashlib
import unicodedata
from pathlib import Path
from pypdf import PdfReader

SUPPORTED_EXTENSIONS = {
    ".pdf", ".txt", ".csv", ".json"
}

MAX_FILE_SIZE = 20 * 1024 * 1024


def clean_text(text):
    text = unicodedata.normalize(
        "NFKC", str(text)
    )
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def decode_text(data):

    for encoding in [
        "utf-8-sig",
        "utf-8",
        "cp949",
        "euc-kr"
    ]:
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue

    raise ValueError("지원하지 않는 인코딩")


def extract_documents(
    filename,
    data,
    exam_name,
    subject="미분류"
):

    filename = Path(filename).name
    extension = Path(filename).suffix.lower()

    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError("지원하지 않는 파일 형식")

    if not data:
        raise ValueError("빈 파일")

    if len(data) > MAX_FILE_SIZE:
        raise ValueError("파일 크기 20MB 초과")

    if not exam_name.strip():
        raise ValueError("시험명 입력 필요")

    file_hash = hashlib.sha256(data).hexdigest()

    extracted = []

    # PDF 파일 처리
    if extension == ".pdf":

        reader = PdfReader(io.BytesIO(data))

        if reader.is_encrypted:
            raise ValueError("암호화된 PDF")

        for i, page in enumerate(reader.pages, 1):

            extracted.append({
                "location": f"page_{i}",
                "text": page.extract_text() or ""
            })

    # TXT 파일 처리
    elif extension == ".txt":

        text = decode_text(data)

        paragraphs = re.split(
            r"\n\s*\n", text
        )

        for i, paragraph in enumerate(
            paragraphs, 1
        ):
            extracted.append({
                "location": f"paragraph_{i}",
                "text": paragraph
            })

    # CSV 파일 처리
    elif extension == ".csv":

        text = decode_text(data)

        reader = csv.DictReader(
            io.StringIO(text)
        )

        for i, row in enumerate(reader, 1):

            values = [
                f"{key}: {value}"
                for key, value in row.items()
                if value is not None
                and str(value).strip()
            ]

            extracted.append({
                "location": f"row_{i}",
                "text": " | ".join(values)
            })

    # JSON 파일 처리
    elif extension == ".json":

        parsed = json.loads(
            decode_text(data)
        )

        if isinstance(parsed, dict):
            parsed = parsed.get(
                "questions", [parsed]
            )

        if not isinstance(parsed, list):
            parsed = [parsed]

        for i, item in enumerate(parsed, 1):

            if isinstance(item, dict):

                text = " | ".join(
                    f"{key}: {value}"
                    for key, value in item.items()
                    if value is not None
                )

            else:
                text = str(item)

            extracted.append({
                "location": f"item_{i}",
                "text": text
            })

    documents = []
    seen_hashes = set()

    for item in extracted:

        text = clean_text(item["text"])

        if not text:
            continue

        content_hash = hashlib.sha256(
            text.encode("utf-8")
        ).hexdigest()

        if content_hash in seen_hashes:
            continue

        seen_hashes.add(content_hash)

        document_id = hashlib.sha256(
            (
                exam_name.strip()
                + "|"
                + subject.strip()
                + "|"
                + file_hash
                + "|"
                + item["location"]
                + "|"
                + content_hash
            ).encode("utf-8")
        ).hexdigest()

        documents.append({
            "id": "UPLOAD_" + document_id,
            "exam": exam_name.strip(),
            "topic": subject.strip(),
            "document": text,
            "source": filename,
            "source_type": "user_uploaded_reference",
            "is_official_exam": None,
            "location": item["location"],
            "file_hash": file_hash,
            "content_hash": content_hash
        })

    if not documents:
        raise ValueError(
            "추출 가능한 텍스트 없음. "
            "이미지 PDF는 OCR 필요"
        )

    return documents
