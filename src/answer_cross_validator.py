
import re
import unicodedata

from fractions import Fraction


def normalize_value(value):

    return " ".join(
        unicodedata.normalize(
            "NFKC", str(value)
        ).strip().casefold().split()
    )


def parse_number(value):

    text = normalize_value(value)

    if len(text) > 100:
        return None

    if not re.fullmatch(
        r"[+-]?(?:\d+(?:\.\d+)?|\.\d+)(?:\s*/\s*[+-]?\d+)?",
        text
    ):
        return None

    try:
        return Fraction(
            text.replace(" ", "")
        )

    except (ValueError, ZeroDivisionError):
        return None


def equivalent_values(left, right):

    a = parse_number(left)
    b = parse_number(right)

    if a is not None and b is not None:
        return a == b

    return normalize_value(left) == normalize_value(right)


def equivalent_reasoning_values(left, right):

    if equivalent_values(left, right):
        return True

    left_text = normalize_value(left)
    right_text = normalize_value(right)

    def sentence_value(text):

        if not text:
            return text

        # Never alter numeric or symbolic-only values.
        if not re.search(r"[A-Za-z가-힣]", text):
            return text

        return re.sub(r"[.!。]$", "", text).strip()

    return (
        bool(left_text)
        and bool(right_text)
        and sentence_value(left_text)
        == sentence_value(right_text)
    )


def matching_options(value, options):

    return [
        index
        for index, option in enumerate(options, 1)
        if equivalent_values(value, option)
    ]


def inspect_answer(options, answer, stated_value=None):

    issues = []

    if (
        not isinstance(options, list)
        or len(options) not in (4, 5)
        or not all(
            isinstance(o, str) and o.strip()
            for o in options
        )
    ):
        return ["INVALID_OPTIONS"]

    if type(answer) is not int or not 1 <= answer <= len(options):
        return ["INVALID_ANSWER_RANGE"]

    for i in range(len(options)):

        for j in range(i + 1, len(options)):

            if equivalent_values(
                options[i], options[j]
            ):
                issues.append(
                    "EQUIVALENT_DUPLICATE_OPTIONS"
                )

    if stated_value is not None:

        matches = matching_options(
            stated_value, options
        )

        if not matches:
            issues.append("STATED_VALUE_NOT_FOUND")

        elif len(matches) > 1:
            issues.append("MULTIPLE_MATCHING_OPTIONS")

        elif matches[0] != answer:
            issues.append("ANSWER_VALUE_MISMATCH")

    return list(dict.fromkeys(issues))


def inspect_explicit_answer_numbers(
    options,
    answer,
    reasoning
):

    if (
        not isinstance(options, list)
        or type(answer) is not int
        or not 1 <= answer <= len(options)
        or not isinstance(reasoning, str)
    ):
        return []

    text = unicodedata.normalize(
        "NFKC", reasoning
    )

    declarations = []

    # Explicit corrections:
    # 정답은 1번이 아니라 2번이다.
    # 정답은 1번 0이 아니라 2번 1이므로

    correction_pattern = (
        r"정답\s*(?:은|이|:|=)?\s*"
        r"\d{1,2}\s*번"
        r"[^.!?\n]{0,40}?"
        r"(?:아니라|아니고)\s*"
        r"(\d{1,2})\s*번"
    )

    def collect_correction(match):

        declarations.append(
            int(match.group(1))
        )

        return " " * len(match.group(0))

    remaining = re.sub(
        correction_pattern,
        collect_correction,
        text
    )

    # Explicit answer-number declaration.
    # 정답 번호는 2이다.
    # 정답 번호: 2

    number_pattern = (
        r"정답\s*번호\s*"
        r"(?:는|가|은|이|:|=)?\s*"
        r"(\d{1,2})(?![\d.])"
        r"(?:\s*번)?"
        r"(?!\s*(?:이\s*아니|가\s*아니|아님))"
    )

    for match in re.finditer(
        number_pattern, remaining
    ):

        declarations.append(
            int(match.group(1))
        )

    # Explicit option declaration.
    # Bare numerical answer values are excluded.

    option_pattern = (
        r"정답\s*(?:은|이|:|=)?\s*"
        r"(\d{1,2})\s*번"
        r"(?!\s*(?:이\s*아니|가\s*아니|아님))"
    )

    for match in re.finditer(
        option_pattern, remaining
    ):

        declarations.append(
            int(match.group(1))
        )

    reverse_pattern = (
        r"(?:선택지\s*)?"
        r"(\d{1,2})\s*번\s*"
        r"(?:이|가|은|는)?\s*"
        r"정답(?:이다|입니다|임)"
    )

    for match in re.finditer(
        reverse_pattern, remaining
    ):

        declarations.append(
            int(match.group(1))
        )

    numbers = set(declarations)

    issues = []

    if any(
        not 1 <= number <= len(options)
        for number in numbers
    ):

        issues.append(
            "STATED_NUMBER_OUT_OF_RANGE"
        )

    if len(numbers) > 1:

        issues.append(
            "AMBIGUOUS_ANSWER_STATEMENT"
        )

    elif numbers and answer not in numbers:

        issues.append(
            "FINAL_ANSWER_INDEX_MISMATCH"
        )

    return issues


def inspect_reasoning(options, answer, reasoning):

    issues = inspect_answer(options, answer)

    if issues:
        return issues

    if not isinstance(reasoning, str):
        return ["INVALID_REASONING"]

    text = unicodedata.normalize(
        "NFKC", reasoning
    )

    declarations = []

    # Explicit answer-number validation.
    issues.extend(
        inspect_explicit_answer_numbers(
            options, answer, reasoning
        )
    )

    # Explicit option-to-answer conclusion.

    conclusion_pattern = (
        r"선택지\s*([1-5])\s*번"
        r"(?:\s*['\"‘’“”]"
        r"([^'\"‘’“”\n]+)"
        r"['\"‘’“”])?"
        r"\s*(?:이|가|은|는)?\s*"
        r"정답(?:입니다|이다|임)"
    )

    for match in re.finditer(
        conclusion_pattern, text
    ):

        declarations.append((
            int(match.group(1)),
            match.group(2)
        ))

    # Structured final answer:
    # 정답: 3번, 내용: 3
    # 정답 번호: 3, 실제 선택지 내용: 3

    value_pattern = (
        r"정답\s*(?:번호\s*)?"
        r"(?:은|이|:|=)?\s*"
        r"([1-5])\s*(?:번)?"
        r"\s*[,;]\s*"
        r"(?:실제\s*선택지\s*)?"
        r"내용\s*:\s*([^\n]+)"
    )

    for match in re.finditer(
        value_pattern, text
    ):

        value = match.group(2).strip()

        value = re.sub(
            r"[.!。]\s*$", "", value
        )

        value = value.strip(
            "'\"‘’“”"
        ).strip()

        declarations.append((
            int(match.group(1)),
            value
        ))

    numbers = {
        number
        for number, _ in declarations
    }

    if len(numbers) > 1:

        issues.append(
            "AMBIGUOUS_ANSWER_STATEMENT"
        )

    elif numbers and answer not in numbers:

        issues.append(
            "ANSWER_NUMBER_MISMATCH"
        )

    for number, value in declarations:

        if not 1 <= number <= len(options):

            issues.append(
                "STATED_NUMBER_OUT_OF_RANGE"
            )

            continue

        if value is not None:

            if not equivalent_reasoning_values(
                value,
                options[number - 1]
            ):

                issues.append(
                    "STATED_OPTION_VALUE_MISMATCH"
                )

            matches = [
                index
                for index, option in enumerate(options, 1)
                if equivalent_reasoning_values(
                    value, option
                )
            ]

            if not matches:
                issues.append("STATED_VALUE_NOT_FOUND")

            elif len(matches) > 1:
                issues.append("MULTIPLE_MATCHING_OPTIONS")

            elif matches[0] != answer:
                issues.append("ANSWER_VALUE_MISMATCH")

    return list(dict.fromkeys(issues))
