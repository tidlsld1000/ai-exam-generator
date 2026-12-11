
import json

from uuid import uuid4
from datetime import datetime, timezone
from copy import deepcopy

from quality_gate import (
    release_questions,
    question_fingerprint
)


def now():

    return datetime.now(
        timezone.utc
    ).isoformat()


class ExamGradingEngine:

    def __init__(self, approved_records):

        records = release_questions(
            approved_records
        )

        if not records:
            raise ValueError("승인 문제 없음")

        self._records = deepcopy(records)
        self._sessions = {}

    def available_exams(self):

        counts = {}

        for record in self._records:

            exam = record["exam"]

            counts[exam] = (
                counts.get(exam, 0) + 1
            )

        return counts

    def start_exam(self, exam_name, count=None):

        if not isinstance(exam_name, str):
            raise ValueError("잘못된 시험명")

        if not exam_name.strip():
            raise ValueError("빈 시험명")

        records = [
            r for r in self._records
            if r["exam"] == exam_name.strip()
        ]

        records = release_questions(records)

        if not records:
            raise ValueError("승인된 시험 문제 없음")

        if count is None:
            count = len(records)

        if (
            type(count) is not int
            or count < 1
            or count > len(records)
        ):

            raise ValueError("출제 가능 문제 수 초과")

        records = deepcopy(records[:count])

        session_id = uuid4().hex

        private_questions = {}

        public_questions = []

        for i, record in enumerate(records, 1):

            q = record["question"]

            item_id = f"ITEM{i:03d}"

            private_questions[item_id] = record

            public_questions.append({
                "item_id": item_id,
                "question": q["question"],
                "options": deepcopy(q["options"]),
                "topic": q.get("topic", "미분류"),
                "difficulty": q.get(
                    "difficulty", "미분류"
                )
            })

        self._sessions[session_id] = {
            "session_id": session_id,
            "exam": exam_name.strip(),
            "started_at": now(),
            "status": "IN_PROGRESS",
            "questions": private_questions
        }

        return {
            "session_id": session_id,
            "exam": exam_name.strip(),
            "question_count": count,
            "questions": public_questions
        }

    @staticmethod
    def validate_answers(answers, valid_ids, choice_counts=None):

        if not isinstance(answers, dict):
            raise ValueError("답안은 딕셔너리여야 함")

        if not set(answers).issubset(valid_ids):
            raise ValueError("존재하지 않는 문제 ID")

        for item_id, value in answers.items():

            limit = (
                choice_counts[item_id]
                if choice_counts is not None
                else 4
            )

            if (
                type(value) is not int
                or not 1 <= value <= limit
            ):

                raise ValueError(f"답안은 1~{limit} 정수")

    def submit_exam(self, session_id, answers):

        if session_id not in self._sessions:
            raise ValueError("존재하지 않는 세션")

        session = self._sessions[session_id]

        if session["status"] != "IN_PROGRESS":
            raise ValueError("이미 제출된 시험")

        private = session["questions"]

        self.validate_answers(
            answers,
            set(private),
            {
                item_id: len(record["question"]["options"])
                for item_id, record in private.items()
            }
        )

        details = []
        wrong_notes = []

        topic_stats = {}
        difficulty_stats = {}

        for item_id, record in private.items():

            q = record["question"]

            if not release_questions([record]):
                raise ValueError("미승인 문제 발견")

            if (
                record["decision"]["fingerprint"]
                != question_fingerprint(q)
            ):

                raise ValueError("문제 무결성 오류")

            selected = answers.get(item_id)

            correct_answer = q["answer"]

            is_correct = selected == correct_answer

            if selected is None:
                status = "UNANSWERED"

            elif is_correct:
                status = "CORRECT"

            else:
                status = "INCORRECT"

            topic = q.get("topic", "미분류")

            difficulty = q.get(
                "difficulty", "미분류"
            )

            detail = {
                "item_id": item_id,
                "question_id": q["question_id"],
                "source_exam_id": record["exam_id"],
                "question": q["question"],
                "options": deepcopy(q["options"]),
                "selected_answer": selected,
                "correct_answer": correct_answer,
                "correct_option":
                    q["options"][correct_answer - 1],
                "explanation": q["explanation"],
                "topic": topic,
                "difficulty": difficulty,
                "status": status
            }

            details.append(detail)

            if not is_correct:

                wrong_notes.append({
                    **deepcopy(detail),
                    "review_status": "PENDING"
                })

            for stats, key in [
                (topic_stats, topic),
                (difficulty_stats, difficulty)
            ]:

                entry = stats.setdefault(
                    key,
                    {
                        "total": 0,
                        "correct": 0,
                        "incorrect": 0,
                        "unanswered": 0
                    }
                )

                entry["total"] += 1

                entry[status.lower()] += 1

        total = len(details)

        correct = sum(
            d["status"] == "CORRECT"
            for d in details
        )

        incorrect = sum(
            d["status"] == "INCORRECT"
            for d in details
        )

        unanswered = sum(
            d["status"] == "UNANSWERED"
            for d in details
        )

        for stats in [
            topic_stats,
            difficulty_stats
        ]:

            for entry in stats.values():

                entry["accuracy"] = round(
                    entry["correct"]
                    / entry["total"] * 100,
                    2
                )

        weak_topics = sorted(
            [
                {
                    "topic": topic,
                    **entry
                }
                for topic, entry
                in topic_stats.items()
                if entry["correct"] < entry["total"]
            ],
            key=lambda x: (
                x["accuracy"],
                -x["total"],
                x["topic"]
            )
        )

        result = {
            "session_id": session_id,
            "exam": session["exam"],
            "started_at": session["started_at"],
            "submitted_at": now(),
            "total": total,
            "correct": correct,
            "incorrect": incorrect,
            "unanswered": unanswered,
            "score": round(
                correct / total * 100,
                2
            ),
            "topic_stats": topic_stats,
            "difficulty_stats": difficulty_stats,
            "weak_topics": weak_topics,
            "details": details,
            "wrong_notes": wrong_notes
        }

        session["status"] = "SUBMITTED"

        session["result"] = deepcopy(result)

        return deepcopy(result)

    def get_result(self, session_id):

        session = self._sessions.get(
            session_id
        )

        if (
            not session
            or session["status"] != "SUBMITTED"
        ):

            raise ValueError("채점 완료 결과 없음")

        return deepcopy(session["result"])
