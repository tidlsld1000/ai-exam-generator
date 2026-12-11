import re
import unicodedata


def clean_text(value):
    return " ".join(
        unicodedata.normalize(
            "NFKC", str(value or "")
        ).split()
    )


def lookup_key(value):
    return re.sub(
        r"\s+", "", clean_text(value)
    ).casefold()


EXAM_ALIASES = {
    "수능": "대학수학능력시험",
    "대학수학능력시험": "대학수학능력시험",
    "대학수학능력시험(수능)": "대학수학능력시험",
    "정처기": "정보처리기사",
    "정처산기": "정보처리산업기사",
    "한능검": "한국사능력검정시험",
    "산안기": "산업안전기사",
    "산안산기": "산업안전산업기사",
    "컴활1급": "컴퓨터활용능력 1급",
    "컴활2급": "컴퓨터활용능력 2급",
    "전산기": "전기산업기사",
    "정처기필기": "정보처리기사 필기",
    "sqld": "SQLD",
    "adsp": "ADsP",
    "adp": "ADP",
    "토익": "TOEIC",
    "토플": "TOEFL"
}


def normalize_exam(value):
    text = clean_text(value)
    return EXAM_ALIASES.get(
        lookup_key(text), text
    )


def normalize_subject(value):
    return clean_text(value)


def normalize_topic(exam, subject, topic):
    text = clean_text(topic)
    subject_key = lookup_key(subject)

    if subject_key in {
        "수학", "수학1", "수학2",
        "수학i", "수학ii", "미적분"
    }:
        aliases = {
            "극한": "함수의 극한",
            "연속": "함수의 연속",
            "미분": "미분법",
            "적분": "적분법"
        }

        return aliases.get(
            lookup_key(text), text
        )

    if subject_key == "영어":
        aliases = {
            "빈칸": "빈칸 추론",
            "순서": "글의 순서 배열",
            "삽입": "문장 삽입"
        }

        return aliases.get(
            lookup_key(text), text
        )

    if subject_key == "자료구조":
        if lookup_key(text) == "스택큐":
            return "스택과 큐"

    if exam == "한국사능력검정시험":
        aliases = {
            "고려": "고려시대",
            "조선": "조선시대"
        }

        return aliases.get(
            lookup_key(text), text
        )

    return text


def normalize_request(request):
    result = dict(request)

    result["exam"] = normalize_exam(
        result.get("exam", "")
    )

    result["subject"] = normalize_subject(
        result.get("subject", "")
    )

    result["topic"] = normalize_topic(
        result["exam"],
        result["subject"],
        result.get("topic", "")
    )

    return result
