
import re
import json
import hashlib
from answer_cross_validator import inspect_reasoning


def question_fingerprint(question):

    payload = json.dumps(
        question,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":")
    )

    return hashlib.sha256(
        payload.encode("utf-8")
    ).hexdigest()


class QualityGate:

    @staticmethod
    def inspect_ai_consistency(review):

        issues = []

        if not review:

            return ["MISSING_AI_REVIEW"]

        reasoning = review.get(
            "independent_reasoning", ""
        )

        answer = review.get(
            "independent_answer"
        )

        verdict = review.get(
            "independent_verdict"
        )

        if not isinstance(reasoning, str):

            return ["INVALID_AI_REASONING"]

        # 명시적인 정답 결론만 탐지한다.
        # 자연어 전체의 의미를 이해하는 검사는 아니다.

        patterns = [
            r"정답(?:은|이|:)?\s*([1-5])\s*번",
            r"정답(?:은|이|:)?[^.\n]{0,40}"
            r"\(([1-5])번\)",
            r"선택지\s*([1-5])번이"
        ]

        mentioned = set()

        for pattern in patterns:

            mentioned.update(
                int(n)
                for n in re.findall(
                    pattern, reasoning
                )
            )

        if len(mentioned) == 1:

            stated_answer = next(iter(mentioned))

            if (
                verdict == "SOLVABLE"
                and stated_answer != answer
            ):

                issues.append(
                    "AI_ANSWER_REASONING_MISMATCH"
                )

        elif len(mentioned) > 1:

            issues.append(
                "AI_CONCLUSION_AMBIGUOUS"
            )

        if verdict == "SOLVABLE":

            if type(answer) is not int or not 1 <= answer <= 5:

                issues.append(
                    "AI_INVALID_ANSWER"
                )

            if re.search(
                r"NO_CORRECT_OPTION이\s*맞음"
                r"|정확한\s*정답이\s*옵션에\s*없"
                r"|정답이\s*선택지에\s*없",
                reasoning
            ):

                issues.append(
                    "AI_VERDICT_REASONING_MISMATCH"
                )

        elif answer != 0:

            issues.append(
                "AI_INVALID_VERDICT_ANSWER"
            )

        return issues

    @staticmethod
    def decide(
        question,
        rule,
        review,
        trusted_evidence=None
    ):

        issues = QualityGate.inspect_ai_consistency(
            review
        )

        if (
            review
            and review.get("independent_verdict") == "SOLVABLE"
        ):

            cross_issues = inspect_reasoning(
                question.get("options", []),
                review.get("independent_answer"),
                review.get("independent_reasoning", "")
            )

            issues.extend(
                "CROSS_" + issue
                for issue in cross_issues
            )

            issues = list(dict.fromkeys(issues))

        fingerprint = question_fingerprint(
            question
        )

        # trusted_evidence는 서버 내부의 검증된
        # 계산기 또는 검토 절차에서만 제공해야 한다.
        # AI 응답이나 사용자 입력으로 받으면 안 된다.

        evidence_valid = (
            isinstance(trusted_evidence, dict)
            and trusted_evidence.get("fingerprint")
                == fingerprint
            and trusted_evidence.get("answer")
                == question.get("answer")
            and trusted_evidence.get(
                "explanation_verified"
            ) is True
            and trusted_evidence.get(
                "verified"
            ) is True
        )

        if rule.get("status") == "BLOCKED":

            status = "REGENERATION_REQUIRED"

            reason = "Python 규칙 검사 실패"

        elif rule.get("status") != "RULES_PASSED":

            status = "REGENERATION_REQUIRED"

            reason = "필수 자료 또는 규칙 검토 필요"

        elif evidence_valid:

            status = "APPROVED"

            reason = "신뢰된 독립 검증 근거 확인"

        elif not review:

            status = "QUARANTINED"

            reason = "독립 검증 결과 없음"

        elif issues:

            status = "QUARANTINED"

            reason = "AI 응답 일관성 오류"

        elif review.get(
            "independent_verdict"
        ) in {
            "MISSING_CONTEXT",
            "NO_CORRECT_OPTION",
            "MULTIPLE_CORRECT_OPTIONS"
        }:

            status = "REGENERATION_REQUIRED"

            reason = "AI 출제 부적합 판단"

        elif review.get(
            "status"
        ) != "ANSWER_AGREEMENT":

            status = "QUARANTINED"

            reason = "독립 정답 검증 불일치"

        else:

            status = "QUARANTINED"

            reason = "정답 일치, 해설 독립 검증 필요"

        return {
            "question_id": question.get(
                "question_id"
            ),
            "fingerprint": fingerprint,
            "status": status,
            "reason": reason,
            "ai_consistency_issues": issues,
            "trusted_evidence": trusted_evidence,
            "release_approved":
                status == "APPROVED"
        }


def release_questions(records):

    released = []

    for record in records:

        decision = record["decision"]

        question = record["question"]

        if (
            decision["status"] == "APPROVED"
            and decision["release_approved"] is True
            and decision["fingerprint"]
                == question_fingerprint(question)
        ):

            released.append(record)

    return released
