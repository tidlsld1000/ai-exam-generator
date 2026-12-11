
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

    def inspect(self, question, allowed_ids=None):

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
                allowed_ids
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
