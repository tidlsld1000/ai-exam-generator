
import json

from pathlib import Path
from copy import deepcopy
from datetime import datetime, timezone

from quality_gate import (
    QualityGate,
    question_fingerprint,
    release_questions
)

from quality_validator import QuestionQualityValidator
from web_exam_service import atomic_json


def read_json(path):

    return json.loads(
        Path(path).read_text(encoding="utf-8")
    )


def record_key(record):

    return (
        record["exam_id"],
        record["question"]["question_id"]
    )



def load_reference_registry(root):

    root = Path(root)

    base_path = (
        root /
        "data/processed/integrated_documents.json"
    )

    web_path = (
        root /
        "data/web_workspace/documents.json"
    )

    base = read_json(base_path)

    if not isinstance(base, list):
        raise ValueError("기본 참고 자료 형식 오류")

    documents = {}

    def validate_document(doc):

        if not isinstance(doc, dict):
            raise ValueError("참고 문서 형식 오류")

        for field in (
            "id", "exam", "topic",
            "document", "content_hash"
        ):

            value = doc.get(field)

            if not isinstance(value, str) or not value.strip():
                raise ValueError(
                    "참고 문서 필수 정보 누락: " + field
                )

    for doc in base:

        validate_document(doc)

        if doc["id"] in documents:
            raise ValueError("기본 참고 문서 ID 중복")

        documents[doc["id"]] = doc

    if not web_path.exists():
        return list(documents.values())

    web = read_json(web_path)

    if not isinstance(web, list):
        raise ValueError("웹 참고 자료 형식 오류")

    seen = set()

    for doc in web:

        validate_document(doc)

        doc_id = doc["id"]

        if doc_id in seen:
            raise ValueError("웹 참고 문서 ID 중복")

        seen.add(doc_id)

        if doc_id in documents:

            if documents[doc_id] != doc:
                raise ValueError(
                    "기존 참고 문서 변경 또는 ID 충돌"
                )

            continue

        if doc.get("source_type") != "user_uploaded_reference":
            raise ValueError("웹 참고 자료 출처 오류")

        if doc.get("is_official_exam") is True:
            raise ValueError("공식 기출 허위 표시")

        documents[doc_id] = doc

    return list(documents.values())


class QuestionBankV2:

    def __init__(
        self,
        root,
        bank_path=None,
        candidate_path=None
    ):

        self.root = Path(root)

        self.bank_path = Path(
            bank_path or
            self.root /
            "data/question_bank/approved_new.json"
        )

        self.candidate_path = Path(
            candidate_path or
            self.root /
            "data/question_bank/candidates.json"
        )

        self.base_path = (
            self.root /
            "outputs/approved_questions.json"
        )

        self.gate = QualityGate()
        self.validator = QuestionQualityValidator()

        self.bank_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        self.candidate_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        if not self.bank_path.exists():
            atomic_json(self.bank_path, [])

        if not self.candidate_path.exists():
            atomic_json(self.candidate_path, [])

    def list_candidates(self):

        return read_json(self.candidate_path)

    def list_new(self):

        records = read_json(self.bank_path)

        released = release_questions(records)

        if len(released) != len(records):

            raise ValueError(
                "신규 문제은행 무결성 오류"
            )

        for record in released:

            evidence = record["decision"].get(
                "trusted_evidence"
            )

            if not isinstance(evidence, dict):

                raise ValueError(
                    "승인 검토 근거 누락"
                )

            if (
                evidence.get("verified") is not True
                or evidence.get(
                    "explanation_verified"
                ) is not True
                or evidence.get("fingerprint")
                != question_fingerprint(
                    record["question"]
                )
                or evidence.get("answer")
                != record["question"]["answer"]
                or evidence.get("method")
                != "HUMAN_REVIEW_ATTESTED"
            ):

                raise ValueError(
                    "신규 승인 근거 불일치"
                )

        return released

    def all_approved(self):

        base = release_questions(
            read_json(self.base_path)
        )

        new = self.list_new()

        combined = base + new

        keys = [
            record_key(record)
            for record in combined
        ]

        if len(keys) != len(set(keys)):

            raise ValueError(
                "문제은행 ID 충돌"
            )

        return combined

    def statistics(self):

        records = self.all_approved()

        exams = {}

        for record in records:

            name = record["exam"]

            exams[name] = exams.get(name, 0) + 1

        return {
            "base_approved": len(
                release_questions(
                    read_json(self.base_path)
                )
            ),
            "new_approved": len(self.list_new()),
            "total_approved": len(records),
            "candidates": len(
                self.list_candidates()
            ),
            "exams": exams
        }

    def import_batch(self, batch):

        if batch.get("is_official_exam") is not False:

            raise ValueError(
                "AI 생성 자료 표시 오류"
            )

        records = batch.get("records")

        if not isinstance(records, list) or not records:

            raise ValueError(
                "생성 문제 없음"
            )

        if batch.get("question_count") != len(records):

            raise ValueError(
                "생성 문제 수 불일치"
            )

        current = self.list_candidates()

        existing = {
            record_key(r): r
            for r in current
        }

        added = 0

        for record in records:

            record = deepcopy(record)

            subject = batch["request"].get("subject")
            if not isinstance(subject, str) or not subject.strip():
                raise ValueError("과목 정보 누락")

            mode = batch.get("generation_mode")
            if mode not in {"RAG", "GENERAL"}:
                raise ValueError("출제 방식 오류")

            record["reference_context"] = {
                "exam": batch["request"]["exam"],
                "subject": subject.strip(),
                "generation_mode": mode
            }

            q = record["question"]
            decision = record["decision"]

            if (
                decision.get("fingerprint")
                != question_fingerprint(q)
            ):

                raise ValueError(
                    "생성 문제 지문 또는 정답 변조"
                )

            if (
                decision.get("release_approved")
                is not False
            ):

                raise ValueError(
                    "외부 자동 승인 자료 등록 차단"
                )

            if decision.get("status") not in {
                "QUARANTINED",
                "REGENERATION_REQUIRED"
            }:

                raise ValueError(
                    "등록할 수 없는 심사 상태"
                )

            if record["exam"] != batch["request"]["exam"]:

                raise ValueError(
                    "시험명 불일치"
                )

            key = record_key(record)

            if key in existing:

                if existing[key] != record:

                    raise ValueError(
                        "동일 문제 ID 데이터 충돌"
                    )

                continue

            existing[key] = record

            current.append(record)

            added += 1

        atomic_json(
            self.candidate_path,
            current
        )

        return added

    def approve(
        self,
        exam_id,
        question_id,
        reviewed_answer,
        explanation_verified,
        reviewer,
        review_details,
        content_verified=False
    ):

        if type(reviewed_answer) is not int:

            raise ValueError(
                "검토 정답은 정수여야 합니다."
            )

        if reviewed_answer not in (1, 2, 3, 4, 5):

            raise ValueError(
                "검토 정답 범위 오류"
            )

        if explanation_verified is not True:

            raise ValueError(
                "해설 검토 확인 필요"
            )

        if content_verified is not True:

            raise ValueError(
                "문제 내용 검토 확인 필요"
            )

        if (
            not isinstance(reviewer, str)
            or not reviewer.strip()
        ):

            raise ValueError(
                "검토자 이름 필요"
            )

        if (
            not isinstance(review_details, str)
            or len(review_details.strip()) < 20
        ):

            raise ValueError(
                "구체적인 검토 근거 필요"
            )

        matches = [
            r for r in self.list_candidates()
            if record_key(r) ==
            (exam_id, question_id)
        ]

        if len(matches) == 1:
            if not 1 <= reviewed_answer <= len(
                matches[0]["question"]["options"]
            ):
                raise ValueError("검토 정답 범위 오류")

        if len(matches) != 1:

            raise ValueError(
                "검토 대상 문제 없음 또는 중복"
            )

        record = deepcopy(matches[0])

        q = record["question"]

        fingerprint = question_fingerprint(q)

        if (
            record["decision"]["fingerprint"]
            != fingerprint
        ):

            raise ValueError(
                "검토 대상 문제 무결성 오류"
            )

        if record["decision"]["status"] != "QUARANTINED":

            raise ValueError(
                "재생성 대상 문제 승인 불가"
            )

        if reviewed_answer != q["answer"]:

            raise ValueError(
                "검토 정답과 생성 정답 불일치"
            )

        rule = record.get("rule_review")
        independent = record.get("independent_review")

        if not isinstance(rule, dict):

            raise ValueError(
                "규칙 검사 기록 없음"
            )

        if rule.get("status") != "RULES_PASSED":

            raise ValueError(
                "규칙 검사 미통과"
            )

        # 저장된 검사 외에 구조 검사를 다시 수행한다.

        context = record.get("reference_context")

        if not isinstance(context, dict):
            raise ValueError("참고 자료 검증 정보 누락")

        if context.get("exam") != record["exam"]:
            raise ValueError("참고 자료 시험명 불일치")

        subject = context.get("subject")

        if not isinstance(subject, str) or not subject.strip():
            raise ValueError("참고 자료 과목 정보 누락")

        mode = context.get("generation_mode")

        if mode not in {"RAG", "GENERAL"}:
            raise ValueError("출제 방식 오류")

        source_ids = q.get("source_ids", [])

        if not isinstance(source_ids, list):
            raise ValueError("참고 문서 ID 형식 오류")

        if not all(isinstance(s, str) for s in source_ids):
            raise ValueError("참고 문서 ID 형식 오류")

        if mode == "GENERAL":

            if source_ids:
                raise ValueError("일반 출제의 참고 문서 혼입")

            allowed_ids = set()

        else:

            if not source_ids:
                raise ValueError("RAG 참고 문서 누락")

            registry_path = (
                self.root /
                "data/processed/integrated_documents.json"
            )

            if not registry_path.is_file():
                raise ValueError("참고 문서 저장소 없음")

            documents = load_reference_registry(self.root)

            if not isinstance(documents, list):
                raise ValueError("참고 문서 저장소 오류")

            def normalized(value):
                return " ".join(
                    str(value).casefold().split()
                )

            allowed_ids = {
                doc["id"]
                for doc in documents
                if normalized(doc.get("exam", ""))
                == normalized(record["exam"])
                and normalized(doc.get("topic", ""))
                == normalized(subject)
            }

            if not set(source_ids).issubset(allowed_ids):
                raise ValueError(
                    "미등록 또는 다른 시험·과목 참고 문서"
                )

        fresh_rule = self.validator.inspect(
            q,
            allowed_ids=allowed_ids
        )

        if fresh_rule["status"] != "RULES_PASSED":

            raise ValueError(
                "신규 구조 검사 미통과"
            )

        if not isinstance(independent, dict):

            raise ValueError(
                "독립 정답 검증 기록 없음"
            )

        if (
            independent.get("status")
            != "ANSWER_AGREEMENT"
            or independent.get("independent_verdict")
            != "SOLVABLE"
            or independent.get("independent_answer")
            != reviewed_answer
            or independent.get("original_answer")
            != reviewed_answer
            or independent.get("answer_agreement")
            is not True
        ):

            raise ValueError(
                "독립 정답 검증 불일치"
            )

        if self.gate.inspect_ai_consistency(
            independent
        ):

            raise ValueError(
                "독립 풀이 일관성 오류"
            )

        existing = self.all_approved()

        if any(
            record_key(r) == (exam_id, question_id)
            for r in existing
        ):

            raise ValueError(
                "이미 승인된 문제"
            )

        normalized_question = " ".join(
            q["question"].casefold().split()
        )

        if any(
            r["exam"] == record["exam"]
            and " ".join(
                r["question"]["question"]
                .casefold().split()
            ) == normalized_question
            for r in existing
        ):

            raise ValueError(
                "동일 문제 중복 승인 차단"
            )

        evidence = {
            "fingerprint": fingerprint,
            "answer": reviewed_answer,
            "verified": True,
            "explanation_verified": True,
            "method": "HUMAN_REVIEW_ATTESTED",
            "details": review_details.strip(),
            "scope": "SINGLE_QUESTION",
            "reviewer": reviewer.strip(),
            "reviewed_at": datetime.now(
                timezone.utc
            ).isoformat()
        }

        decision = self.gate.decide(
            q,
            fresh_rule,
            independent,
            trusted_evidence=evidence
        )

        if (
            decision.get("status") != "APPROVED"
            or decision.get("release_approved")
            is not True
        ):

            raise ValueError(
                "최종 승인 정책 미충족"
            )

        record["decision"] = decision

        record["dataset"] = (
            "HUMAN_REVIEWED_WEB_GENERATED"
        )

        record["is_official_exam"] = False

        new = self.list_new()

        new.append(record)

        atomic_json(self.bank_path, new)

        return deepcopy(record)
