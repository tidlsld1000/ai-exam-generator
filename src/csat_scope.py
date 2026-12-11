
import unicodedata

SUPPORTED_EXAM = "대학수학능력시험"

SUPPORTED_SUBJECTS = (
    "국어",
    "수학",
    "영어"
)

def scope_key(value):

    if not isinstance(value, str):
        raise ValueError("시험명과 과목명은 문자열이어야 합니다.")

    return "".join(
        unicodedata.normalize(
            "NFKC", value
        ).casefold().split()
    )

EXAM_ALIASES = {
    "수능": SUPPORTED_EXAM,
    "대학수학능력시험": SUPPORTED_EXAM,
    "대학수학능력시험(수능)": SUPPORTED_EXAM,
    "csat": SUPPORTED_EXAM
}

SUBJECT_ALIASES = {
    "국어": "국어",
    "국어영역": "국어",
    "수학": "수학",
    "수학영역": "수학",
    "영어": "영어",
    "영어영역": "영어"
}

def normalize_csat_scope(exam, subject):

    exam_key = scope_key(exam)
    subject_key = scope_key(subject)

    if exam_key not in EXAM_ALIASES:
        raise ValueError(
            "현재 버전은 대학수학능력시험만 지원합니다."
        )

    if subject_key not in SUBJECT_ALIASES:
        raise ValueError(
            "현재 지원 과목은 국어, 수학, 영어입니다."
        )

    return (
        EXAM_ALIASES[exam_key],
        SUBJECT_ALIASES[subject_key]
    )
