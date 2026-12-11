from input_normalizer import normalize_exam


FIVE_CHOICE_EXAMS = frozenset({
    "대학수학능력시험",
    "한국사능력검정시험"
})


FOUR_CHOICE_EXAMS = frozenset({
    "정보처리기사",
    "정보처리기사 필기",
    "정보처리산업기사",
    "전기기사",
    "전기산업기사",
    "산업안전기사",
    "산업안전산업기사",
    "컴퓨터활용능력 1급",
    "컴퓨터활용능력 2급",
    "SQLD"
})


SUPPORTED_CHOICE_COUNTS = (4, 5)


def resolve_exam_format(exam, subject=""):

    exam_name = normalize_exam(exam)

    if not exam_name:
        raise ValueError("시험명 누락")

    if exam_name in FIVE_CHOICE_EXAMS:
        count = 5
        known = True

    elif exam_name in FOUR_CHOICE_EXAMS:
        count = 4
        known = True

    else:
        count = 4
        known = False

    return {
        "exam": exam_name,
        "subject": subject,
        "choice_count": count,
        "question_format": "SINGLE_CHOICE",
        "known_exam_format": known,
        "format_source": (
            "LOCAL_PROFILE" if known
            else "DEFAULT"
        )
    }


def get_choice_count(exam, subject=""):

    return resolve_exam_format(
        exam, subject
    )["choice_count"]


def validate_choice_count(options, expected=None):

    if not isinstance(options, list):
        raise ValueError("선택지는 리스트여야 합니다.")

    count = len(options)

    if count not in SUPPORTED_CHOICE_COUNTS:
        raise ValueError("지원하지 않는 선택지 개수")

    if expected is not None and count != expected:
        raise ValueError("시험별 선택지 개수 불일치")

    return count


def validate_answer_range(answer, options):

    count = validate_choice_count(options)

    if type(answer) is not int:
        raise ValueError("정답 번호는 정수여야 합니다.")

    if not 1 <= answer <= count:
        raise ValueError("정답 번호 범위 오류")

    return True
