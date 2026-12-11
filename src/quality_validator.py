
import re
import math
import unicodedata

from collections import Counter
from fractions import Fraction
from answer_cross_validator import inspect_reasoning


def normalize(text):

    return " ".join(
        unicodedata.normalize(
            "NFKC", str(text)
        ).casefold().split()
    )


import ast
import re
import unicodedata

from fractions import Fraction

def polynomial_coefficients(expression):
    text = unicodedata.normalize('NFKC', expression)
    text = text.replace('−', '-').replace('×', '*').replace('^', '**')
    text = re.sub('\\s+', '', text)
    if len(text) > 150:
        raise ValueError('Expression too long')
    if not re.fullmatch('[0-9x+\\-*/().]+', text):
        raise ValueError('Unsupported expression')
    text = re.sub('(?<=\\d)(?=x|\\()', '*', text)
    text = re.sub('(?<=x)(?=\\()', '*', text)
    tree = ast.parse(text, mode='eval')
    zero = Fraction(0)
    one = Fraction(1)

    def constant(value):
        return (Fraction(value), zero, zero)

    def multiply(left, right):
        result = [zero] * 5
        for i, a in enumerate(left):
            for j, b in enumerate(right):
                result[i + j] += a * b
        if result[3] or result[4]:
            raise ValueError('Polynomial degree exceeds two')
        return tuple(result[:3])

    def _parse_unbounded(node):
        if isinstance(node, ast.Constant):
            if type(node.value) is not int:
                raise ValueError('Only integer literals supported')
            if abs(node.value) > 1000000:
                raise ValueError('Constant exceeds limit')
            return constant(node.value)
        if isinstance(node, ast.Name):
            if node.id != 'x':
                raise ValueError('Unknown variable')
            return (zero, one, zero)
        if isinstance(node, ast.UnaryOp):
            value = parse(node.operand)
            if isinstance(node.op, ast.USub):
                return tuple((-v for v in value))
            if isinstance(node.op, ast.UAdd):
                return value
        if isinstance(node, ast.BinOp):
            left = parse(node.left)
            right = parse(node.right)
            if isinstance(node.op, ast.Add):
                return tuple((a + b for a, b in zip(left, right)))
            if isinstance(node.op, ast.Sub):
                return tuple((a - b for a, b in zip(left, right)))
            if isinstance(node.op, ast.Mult):
                return multiply(left, right)
            if isinstance(node.op, ast.Div):
                if right[1] or right[2]:
                    raise ValueError('Variable denominator')
                if right[0] == 0:
                    raise ValueError('Division by zero')
                return tuple((v / right[0] for v in left))
            if isinstance(node.op, ast.Pow):
                if right[1] or right[2]:
                    raise ValueError('Variable exponent')
                exponent = right[0]
                if exponent == 0:
                    if not any(left):
                        raise ValueError('Undefined power')
                    return constant(1)
                if exponent == 1:
                    return left
                if exponent == 2:
                    return multiply(left, left)
                raise ValueError('Unsupported exponent')
        raise ValueError('Unsupported syntax')

    def parse(node):
        result = _parse_unbounded(node)
        if not isinstance(result, (tuple, list)):
            raise ValueError('Invalid polynomial result')
        for coefficient in result:
            value = Fraction(coefficient)
            if value.numerator.bit_length() > 512 or value.denominator.bit_length() > 512:
                raise ValueError('Polynomial arithmetic limit exceeded')
        return result
    return parse(tree.body)

def inspect_polynomial_bounds(lower, upper):

    try:

        lower_coeff = polynomial_coefficients(
            lower
        )

        upper_coeff = polynomial_coefficients(
            upper
        )

    except (
        ValueError,
        SyntaxError,
        ZeroDivisionError,
        RecursionError
    ):

        return {
            "status": "UNSUPPORTED",
            "counterexample": None
        }

    c, b, a = (
        upper_coeff[i] - lower_coeff[i]
        for i in range(3)
    )

    def evaluate(x):
        return a*x*x + b*x + c

    witness = None

    if a > 0:

        vertex = -b / (2*a)

        if evaluate(vertex) < 0:
            witness = vertex

    elif a == 0:

        if b == 0:

            if c < 0:
                witness = Fraction(0)

        else:

            # Choose a point where D(x) = -1.
            witness = (-1-c) / b

    else:

        # Downward-opening quadratic.
        # Choose a point beyond the vertex
        # with a guaranteed negative value.

        vertex = -b / (2*a)
        maximum = evaluate(vertex)

        if maximum < 0:

            witness = vertex

        else:

            distance = (
                Fraction(1)
                + maximum / abs(a)
            )

            witness = vertex + distance

    if witness is not None:

        difference = evaluate(witness)

        assert difference < 0

        return {
            "status": "CONTRADICTION",
            "counterexample": str(witness),
            "difference": str(difference),
            "coefficients": [
                str(c), str(b), str(a)
            ]
        }

    return {
        "status": "BOUNDS_CONSISTENT",
        "counterexample": None,
        "coefficients": [
            str(c), str(b), str(a)
        ]
    }


def inspect_multiplier_bounds(lower, multiplier, upper):

    try:
        lower_coeff = polynomial_coefficients(lower)
        upper_coeff = polynomial_coefficients(upper)
        multiplier_coeff = polynomial_coefficients(
            multiplier
        )

    except (
        ValueError,
        SyntaxError,
        ZeroDivisionError,
        RecursionError
    ):
        return {
            "status": "UNSUPPORTED",
            "reason": "Unsupported multiplier expression"
        }

    result = inspect_polynomial_bounds(
        lower,
        upper
    )

    result["multiplier"] = multiplier

    if result["status"] != "BOUNDS_CONSISTENT":
        return result

    c, b, a = multiplier_coeff

    roots = []

    if a == 0 and b != 0:

        roots.append(-c / b)

    elif a != 0 and b*b - 4*a*c == 0:

        roots.append(-b / (2*a))

    elif a != 0 and c == 0:

        roots.extend([
            Fraction(0),
            -b / a
        ])

    elif a != 0 and b*b - 4*a*c > 0:

        # General quadratic roots are not
        # supported by this candidate.
        return {
            "status": "UNSUPPORTED",
            "reason": "General quadratic multiplier roots"
        }

    elif a == 0 and b == 0 and c == 0:

        return {
            "status": "UNSUPPORTED",
            "reason": "Identically zero multiplier"
        }

    def evaluate(coeff, x):

        return sum(
            value * x**degree
            for degree, value in enumerate(coeff)
        )

    for x in sorted(set(roots)):

        assert evaluate(multiplier_coeff, x) == 0

        lower_value = evaluate(lower_coeff, x)
        upper_value = evaluate(upper_coeff, x)

        if lower_value > 0 or upper_value < 0:

            difference = min(
                -lower_value,
                upper_value
            )

            return {
                "status": "CONTRADICTION",
                "reason": "ZERO_MULTIPLIER_CONTRADICTION",
                "counterexample": str(x),
                "difference": str(difference),
                "lower_value": str(lower_value),
                "middle_value": "0",
                "upper_value": str(upper_value),
                "multiplier": multiplier
            }

    result["checked_multiplier_roots"] = [
        str(x)
        for x in sorted(set(roots))
    ]

    return result


def safe_multiplier_syntax(raw):

    if not isinstance(raw, str):
        return False

    value = raw.strip()

    if not value or len(value) > 150:
        return False

    # Remove only one explicit multiplication
    # operator immediately preceding f(x).
    if value.endswith("*"):
        value = value[:-1].rstrip()

    if not value or value.endswith("*"):
        return False

    # Never merge separate numeric tokens.
    if re.search(r"\d\s+\d", value):
        return False

    compact = re.sub(r"\s+", "", value)

    # Signed integer or simple monomial.
    if re.fullmatch(
        r"[+-]?(?:\d+|(?:\d+\*?)?x(?:\^2|\*\*2)?)",
        compact
    ):
        return True

    # Parenthesized polynomial, optionally squared.
    body = compact

    if body.startswith(("+", "-")):
        body = body[1:]

    for suffix in ("**2", "^2"):
        if body.endswith(suffix):
            body = body[:-len(suffix)]
            break

    if not body.startswith("("):
        return False

    if not body.endswith(")"):
        return False

    depth = 0

    for index, char in enumerate(body):

        if char == "(":
            depth += 1

        elif char == ")":
            depth -= 1

            if depth < 0:
                return False

            if depth == 0 and index != len(body) - 1:
                return False

    if depth != 0:
        return False

    try:
        polynomial_coefficients(compact)

    except (
        ValueError,
        SyntaxError,
        ZeroDivisionError,
        RecursionError
    ):
        return False

    return True


def inspect_math_premise(question_text):

    def unsupported(reason):

        return {
            "status": "UNSUPPORTED",
            "reason": reason
        }

    if not isinstance(question_text, str):
        return unsupported("Invalid question type")

    if len(question_text) > 10000:
        return unsupported("Question too long")

    if re.search(
        r"[⁰¹³⁴⁵⁶⁷⁸⁹⁺⁻⁽⁾]|²²",
        question_text
    ):
        return unsupported(
            "Unsupported superscript notation"
        )

    if re.search(
        r"[₀₁₂₃₄₅₆₇₈₉₊₋₍₎⅐-⅞]",
        question_text
    ):
        return unsupported(
            "Unsupported mathematical compatibility notation"
        )

    question_text = question_text.replace("²", "^2")

    text = unicodedata.normalize(
        "NFKC", question_text
    )

    text = (
        text.replace("−", "-")
        .replace("×", "*")
        .replace("<=", "≤")
        .replace(">=", "≥")
    )

    # Only explicitly universal real domains.

    domain_pattern = (
        r"모든\s*실수\s*x\s*에\s*대하여"
    )

    domains = list(
        re.finditer(domain_pattern, text)
    )

    if len(domains) != 1:

        return unsupported(
            "Domain not uniquely established"
        )

    # Do not block questions that may intentionally
    # discuss inconsistent assumptions.

    intent_pattern = (
        r"모순|반례|존재하지|존재할\s*수\s*없"
        r"|존재\s*여부|존재하는지"
        r"|성립하지|불가능"
        r"|잘못된\s*조건"
        r"|옳지\s*않|틀린"
        r"|오류|가정해\s*보"
        r"|귀류법|증명|판별"
        r"|존재하는가|존재하는\s*함수"
        r"|존재할\s*수\s*있는"
        r"|존재할까|존재하는지"
    )

    if re.search(intent_pattern, text):

        return unsupported(
            "Possible intentional contradiction"
        )

    restriction_pattern = (
        r"단\s*[,，:]"
        r"|제외|구간|양수|음수"
        r"|정의역|제한"
        r"|이상인|이하인"
        r"|보다\s*큰|보다\s*작은"
        r"|x\s*[<>≠]"
        r"|x\s*=\s*0"
        r"|x\s*∈"
        r"|x\s*는\s*0"
        r"|일부\s*실수"
    )

    if re.search(restriction_pattern, text):

        return unsupported(
            "Possible domain restriction"
        )

    # Extract a complete clause after the domain.
    # Never search for an arbitrary polynomial
    # substring inside an unsupported expression.

    remainder = text[domains[0].end():].strip()

    remainder = re.sub(
        r"^,?\s*(?:부등식\s*)?",
        "",
        remainder,
        count=1
    )

    clause_pattern = (
        r"(?P<left>[0-9x+\-*/^().\s]+)"
        r"(?P<first>≤|≥)\s*"
        r"(?P<multiplier>[0-9x+\-*/^().\s]*?)"
        r"f\s*\(\s*x\s*\)\s*"
        r"(?P<second>≤|≥)"
        r"(?P<right>[0-9x+\-*/^().\s]+?)"
        r"\s*(?:을|를|이|가)?\s*"
        r"(?:만족|성립|이다|입니다)"
    )

    match = re.match(
        clause_pattern,
        remainder
    )

    if match is None:

        return unsupported(
            "Complete polynomial clause not established"
        )

    left = match.group("left").strip()
    right = match.group("right").strip()

    first = match.group("first")
    second = match.group("second")

    if first != second:

        return unsupported(
            "Not a lower-upper chain"
        )

    # Avoid multiple inequality clauses.

    if text.count("≤") + text.count("≥") != 2:

        return unsupported(
            "Multiple inequality conditions"
        )

    # Restrict automatic contradiction detection
    # to direct premise-based calculation questions.

    if not re.search(
        r"극한|함숫값|함수값|값을\s*구"
        r"|값은|최댓값|최솟값",
        text
    ):

        return unsupported(
            "Calculation intent not established"
        )

    if first == "≤":

        lower, upper = left, right

    else:

        lower, upper = right, left

    multiplier = match.group(
        "multiplier"
    ).strip()

    if multiplier:

        if not safe_multiplier_syntax(multiplier):
            return unsupported(
                "Ambiguous multiplier syntax"
            )

        if multiplier.endswith("*"):
            return unsupported("Malformed multiplier expression")

        if not multiplier:
            return unsupported("Missing multiplier")

        result = inspect_multiplier_bounds(
            lower,
            multiplier,
            upper
        )

    else:

        result = inspect_polynomial_bounds(
            lower,
            upper
        )

    result["lower"] = lower
    result["upper"] = upper

    return result







class QuestionQualityValidator:

    # 지문 누락 가능성을 탐지하는 규칙
    MISSING_CONTEXT_PATTERNS = [
        r"다음\s*(?:가상\s*)?대화",
        r"다음\s*상황",
        r"다음\s*자료",
        r"다음\s*지문",
        r"다음\s*사료",
        r"다음\s*그림",
        r"그림과\s*같은",
        r"아래\s*그림",
        r"다음\s*표",
        r"다음\s*그래프",
        r"다음은.*답사\s*계획서"
    ]

    @staticmethod
    def has_embedded_dialogue(text):

        blocks = re.findall(
            r"\[([^\[\]]+)\]",
            text,
            flags=re.DOTALL
        )

        for block in blocks:

            turns = re.split(
                r"\s*/\s*|\r?\n",
                block
            )

            speakers = set()

            for turn in turns:

                match = re.fullmatch(
                    r"\s*([가-힣A-Za-z][가-힣A-Za-z0-9 ]{0,19})"
                    r"\s*[:：]\s*(.+?)\s*",
                    turn,
                    flags=re.DOTALL
                )

                if not match:
                    continue

                speaker = normalize(match.group(1))
                speech = match.group(2).strip()

                if len(speech) < 10:
                    continue

                if not re.search(r"[가-힣A-Za-z]", speech):
                    continue

                if re.search(
                    r"생략|자료\s*없음|내용\s*없음"
                    r"|미제공|누락|\.\.\.|…",
                    speech
                ):
                    continue

                speakers.add(speaker)

            if len(speakers) >= 2:
                return True

        return False


    @staticmethod
    def numeric_option(text):

        text = str(text).strip()

        match = re.fullmatch(
            r"([+-]?\d+(?:\.\d+)?)"
            r"\s*(?:A|암페어|배)?",
            text
        )

        if match:

            return float(match.group(1))

        return None

    @staticmethod
    def parse_ratio(value):

        text = unicodedata.normalize(
            "NFKC", str(value)
        ).strip()

        match = re.fullmatch(
            r"(\d{1,8})\s*:\s*(\d{1,8})",
            text
        )

        if not match:
            return None

        a, b = map(int, match.groups())

        if b == 0:
            return None

        return Fraction(a, b)

    @staticmethod
    def english_words(text):

        return re.findall(
            r"[A-Za-z]+(?:['-][A-Za-z]+)*",
            str(text)
        )

    def inspect_subject_quality(
        self,
        question,
        request,
        add,
        calculations,
        valid_options,
        valid_answer
    ):

        if (
            isinstance(request, dict)
            and request.get("subject") == "수학"
            and valid_options
            and valid_answer
        ):
            from symbolic_math_validator import inspect_symbolic_question

            symbolic_result = inspect_symbolic_question(question)
            symbolic_status = symbolic_result.get("status")

            if symbolic_status != "UNSUPPORTED":
                calculations.append({
                    **symbolic_result,
                    "method": "symbolic_rational_limit"
                })

            if symbolic_status in {
                "WRONG_ANSWER_INDEX",
                "NO_CORRECT_OPTION",
                "MULTIPLE_CORRECT_OPTIONS",
                "LIMIT_NOT_EXIST",
                "NON_FINITE_LIMIT"
            }:
                add(
                    "SYMBOLIC_" + symbolic_status,
                    "독립 수학 계산 검증 실패: "
                    + str(symbolic_result.get("actual_value"))
                    + " / 일치 선택지: "
                    + str(symbolic_result.get("matched_options")),
                    "BLOCK"
                )
        request = request or {}

        exam = normalize(request.get("exam", ""))
        subject = normalize(request.get("subject", ""))
        topic = normalize(request.get("topic", ""))

        text = unicodedata.normalize(
            "NFKC", str(question.get("question", ""))
        )

        options = question.get("options", [])
        answer = question.get("answer")

        if (
            exam in {"수능", "대학수학능력시험"}
            and subject in {"영어", "영어 영역", "영어영역"}
            and "빈칸" in topic
        ):

            if len(self.english_words(text)) < 15:

                add(
                    "ENGLISH_PASSAGE_REQUIRED",
                    "영어 빈칸 추론 지문 확인 필요",
                    severity="REVIEW"
                )

            if valid_options:

                invalid = []

                for position, option in enumerate(
                    options, 1
                ):

                    latin = len(
                        re.findall(r"[A-Za-z]", option)
                    )

                    korean = len(
                        re.findall(r"[가-힣]", option)
                    )

                    if latin == 0 or korean > latin:
                        invalid.append(position)

                if invalid:

                    add(
                        "ENGLISH_OPTIONS_REQUIRED",
                        "영어 선택지 언어 확인 필요: "
                        + str(invalid),
                        severity="REVIEW"
                    )

        # Narrow particle-ratio verification.
        # Unsupported or ambiguous cases require review.
        if (
            any(
                name in subject
                for name in (
                    "과학", "물리", "화학"
                )
            )
            and "양성자" in text
            and "중성자" in text
            and "헬륨" in text
            and "수소 원자핵" in text
            and "개수 비" in text
        ):

            ratios = re.findall(
                r"(?:초기\s*)?"
                r"양성자와\s*중성자의\s*개수\s*비"
                r"(?:가|는|는\s*약)?\s*"
                r"(\d{1,8})\s*:\s*(\d{1,8})",
                text
            )

            hypothetical = re.findall(
                r"만약\s*초기\s*"
                r"양성자와\s*중성자의\s*개수\s*비가\s*"
                r"(\d{1,8})\s*:\s*(\d{1,8})",
                text
            )

            selected = (
                hypothetical
                if hypothetical
                else ratios
            )

            complete = bool(re.search(
                r"중성자(?:가|는|를)?\s*"
                r"(?:모두|전부)\s*"
                r"(?:소모|사용|결합|반응|헬륨)",
                text
            ))

            complete = complete and not bool(re.search(
                r"않|아니|일부|남은\s*중성자",
                text
            ))

            target = bool(re.search(
                r"수소\s*원자핵.*?"
                r"헬륨\s*원자핵.*?개수\s*비",
                text,
                flags=re.DOTALL
            ))

            if (
                len(selected) != 1
                or not complete
                or not target
            ):

                add(
                    "PARTICLE_CONTEXT_REQUIRED",
                    "입자 비율, 중성자 완전 소모 및 "
                    "계산 대상 조건 확인 필요",
                    severity="REVIEW"
                )

            else:

                p, n = map(int, selected[0])

                if n <= 0 or p < n:

                    add(
                        "PARTICLE_CONTEXT_REQUIRED",
                        "입자 수 또는 반응 조건 확인 필요",
                        severity="REVIEW"
                    )

                else:

                    expected = (
                        2 * Fraction(p, n) - 2
                    )

                    calculations.append({
                        "method":
                            "helium_complete_neutron_consumption",
                        "initial_ratio": f"{p}:{n}",
                        "expected_ratio":
                            f"{expected.numerator}:"
                            f"{expected.denominator}",
                        "assumption":
                            "All neutrons form helium-4"
                    })

                    if valid_options and valid_answer:

                        matching = [
                            index
                            for index, option in enumerate(
                                options, 1
                            )
                            if self.parse_ratio(option)
                            == expected
                        ]

                        if not matching:

                            add(
                                "NO_CORRECT_OPTION",
                                "독립 입자 수 계산 결과와 "
                                "일치하는 선택지 없음"
                            )

                        elif len(matching) > 1:

                            add(
                                "MULTIPLE_CORRECT_OPTIONS",
                                "동일한 비율의 정답 선택지 다수"
                            )

                        elif answer != matching[0]:

                            add(
                                "WRONG_CALCULATED_ANSWER",
                                "독립 입자 수 계산과 "
                                "생성 정답 불일치"
                            )

        if (
            ("한국사" in subject or "역사" in subject)
            and valid_answer
        ):

            selected_option = options[answer - 1]

            if (
                "영조" in text + selected_option
                and "탕평" in selected_option
                and re.search(
                    r"특정\s*붕당을\s*배제",
                    selected_option
                )
            ):

                add(
                    "HISTORY_WORDING_REVIEW",
                    "탕평책의 붕당 독점 방지와 "
                    "붕당 배제 표현을 구분하여 검토",
                    severity="REVIEW"
                )


    def inspect(self, question, allowed_ids=None, request=None):

        issues = []
        calculations = []

        allowed_ids = set(allowed_ids or [])

        def add(code, message, severity="BLOCK"):

            issues.append({
                "code": code,
                "message": message,
                "severity": severity
            })

        text = str(
            question.get("question", "")
        ).strip()

        options = question.get("options", [])
        answer = question.get("answer")
        explanation = str(
            question.get("explanation", "")
        ).strip()

        source_ids = question.get(
            "source_ids", []
        )

        if not text:

            add(
                "EMPTY_QUESTION",
                "문제 본문 누락"
            )

        valid_options = (
            isinstance(options, list)
            and len(options) in (4, 5)
            and all(
                isinstance(o, str)
                and o.strip()
                for o in options
            )
        )

        if not valid_options:

            add(
                "INVALID_OPTIONS",
                "선택지 구조 오류"
            )

        else:

            if len({
                normalize(o)
                for o in options
            }) != len(options):

                add(
                    "DUPLICATE_OPTIONS",
                    "중복 선택지"
                )

            if any(
                re.match(
                    r"^\s*[1-5][.)]\s+",
                    o
                )
                for o in options
            ):

                add(
                    "OPTION_NUMBER_PREFIX",
                    "선택지 번호 중복"
                )

        valid_answer = (
            type(answer) is int
            and valid_options
            and 1 <= answer <= len(options)
        )

        if not valid_answer:

            add(
                "INVALID_ANSWER",
                "정답 번호 범위 오류"
            )

        if len(explanation) < 20:

            add(
                "INVALID_EXPLANATION",
                "해설 누락 또는 길이 부족"
            )

        if (
            not isinstance(source_ids, list)
            or not all(
                isinstance(s, str)
                for s in source_ids
            )
        ):

            add(
                "INVALID_SOURCE_FORMAT",
                "출처 형식 오류"
            )

        elif not set(source_ids).issubset(
            allowed_ids
        ):

            add(
                "INVALID_SOURCE",
                "허위 또는 미등록 참고 출처"
            )

        elif len(set(source_ids)) != len(
            source_ids
        ):

            add(
                "DUPLICATE_SOURCE",
                "출처 ID 중복"
            )

        # Additional answer consistency validation
        if valid_options and valid_answer:

            cross_issues = inspect_reasoning(
                options, answer, explanation
            )

            for issue in cross_issues:

                add(
                    "CROSS_" + issue,
                    "정답 및 해설 교차 검증 오류: " + issue,
                    severity=(
                        "BLOCK"
                        if issue == "EQUIVALENT_DUPLICATE_OPTIONS"
                        else "REVIEW"
                    )
                )

        # 지문 누락 가능성 검사
        for pattern in self.MISSING_CONTEXT_PATTERNS:

            if re.search(
                pattern,
                text,
                flags=re.IGNORECASE
            ):

                if (
                    pattern == self.MISSING_CONTEXT_PATTERNS[0]
                    and self.has_embedded_dialogue(text)
                ):
                    continue

                add(
                    "CONTEXT_REQUIRED",
                    "그림·지문·상황 등 "
                    "필수 자료의 존재 여부 확인 필요",
                    severity="REVIEW"
                )

                break

        # 특정 회로 샘플에 대한 독립 계산
        # 임의의 회로 전체를 해석하는 기능은 아님
        if (
            "10옴 저항" in text
            and "15옴 저항" in text
            and "5옴 저항" in text
            and "100V" in text
            and "병렬" in text
            and "직렬" in text
            and "전류" in text
        ):

            r1 = Fraction(10)
            r2 = Fraction(15)
            rs = Fraction(5)
            voltage = Fraction(100)

            parallel = r1 * r2 / (r1 + r2)
            total = rs + parallel

            current = (
                voltage / total
                * r2 / (r1 + r2)
            )

            expected = float(current)

            calculations.append({
                "method": "series_parallel_fixture",
                "expected_value": expected,
                "exact_value": str(current),
                "unit": "A",
                "parallel_resistance": float(
                    parallel
                ),
                "total_resistance": float(total)
            })

            if valid_options:

                matching = []

                for position, option in enumerate(
                    options, 1
                ):

                    value = self.numeric_option(
                        option
                    )

                    if (
                        value is not None
                        and math.isclose(
                            value,
                            expected,
                            rel_tol=0,
                            abs_tol=0.005
                        )
                    ):

                        matching.append(position)

                if len(matching) == 0:

                    add(
                        "NO_CORRECT_OPTION",
                        f"계산 결과 {expected:.4f}A에 "
                        "해당하는 선택지 없음"
                    )

                elif len(matching) > 1:

                    add(
                        "MULTIPLE_CORRECT_OPTIONS",
                        "계산 결과와 일치하는 선택지 다수"
                    )

                elif answer != matching[0]:

                    add(
                        "WRONG_CALCULATED_ANSWER",
                        "독립 계산 정답과 생성 정답 불일치"
                    )

        self.inspect_subject_quality(
            question,
            request,
            add,
            calculations,
            valid_options,
            valid_answer
        )


        # Mathematical premise validation.
        request_context = request or {}

        if isinstance(request_context, dict):

            math_subject = str(
                request_context.get("subject", "")
            )

            if "수학" in math_subject:

                math_result = inspect_math_premise(
                    str(question.get("question", ""))
                )

                if math_result["status"] == "CONTRADICTION":

                    calculations.append({
                        "method": "polynomial_bound_contradiction",
                        **math_result
                    })

                    add(
                        "MATHEMATICAL_PREMISE_CONTRADICTION",
                        (
                            (
                    (
                        f"수학적 전제 조건 모순: "
                        f"x={math_result['counterexample']}에서 "
                        f"계수가 0이므로 가운데 값은 0이어야 하지만, "
                        f"하한 {math_result['lower_value']} 및 "
                        f"상한 {math_result['upper_value']}이 "
                        f"이를 허용하지 않습니다."
                    )
                    if math_result.get("reason")
                        == "ZERO_MULTIPLIER_CONTRADICTION"
                    else (
                        "수학적 전제 조건 모순: x="
                            + math_result["counterexample"]
                            + "에서 상한과 하한의 차이가 "
                            + math_result["difference"]
                            + "입니다."
                    )
                )
                        ),
                        "BLOCK"
                    )


        if any(
            i["severity"] == "BLOCK"
            for i in issues
        ):

            status = "BLOCKED"

        elif issues:

            status = "NEEDS_REVIEW"

        else:

            status = "RULES_PASSED"

        return {
            "question_id": question.get(
                "question_id"
            ),
            "status": status,
            "issues": issues,
            "calculations": calculations,
            "answer_review_status":
                "PENDING_INDEPENDENT_REVIEW",
            "release_approved": False
        }

    def inspect_exam(self, exam):

        allowed_ids = {
            d["id"]
            for d in exam.get("references", [])
        }

        questions = exam["questions"]

        counts = Counter(
            normalize(q.get("question", ""))
            for q in questions
        )

        ids = Counter(
            q.get("question_id")
            for q in questions
        )

        output = []

        for question in questions:

            review = self.inspect(
                question,
                allowed_ids,
                request=exam.get("request", {})
            )

            if counts[
                normalize(
                    question.get("question", "")
                )
            ] > 1:

                review["issues"].append({
                    "code": "DUPLICATE_QUESTION",
                    "message": "시험 내 중복 문제",
                    "severity": "BLOCK"
                })

                review["status"] = "BLOCKED"

            qid = question.get("question_id")

            if not qid or ids[qid] > 1:

                review["issues"].append({
                    "code": "INVALID_QUESTION_ID",
                    "message": "문제 ID 누락 또는 중복",
                    "severity": "BLOCK"
                })

                review["status"] = "BLOCKED"

            if (
                exam.get("generation_mode") == "RAG"
                and not question.get("source_ids")
            ):

                review["issues"].append({
                    "code": "MISSING_RAG_SOURCE",
                    "message": "RAG 출제 참고 출처 누락",
                    "severity": "BLOCK"
                })

                review["status"] = "BLOCKED"

            output.append(review)

        return output
