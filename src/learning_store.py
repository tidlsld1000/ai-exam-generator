
import json
import sqlite3
import hashlib

from pathlib import Path
from contextlib import contextmanager
from datetime import datetime, timezone
from uuid import uuid4

from quality_gate import release_questions


def now():

    return datetime.now(
        timezone.utc
    ).isoformat()


def encode(data):

    return json.dumps(
        data,
        ensure_ascii=False,
        sort_keys=True
    )


def question_key(exam_id, question_id):

    return hashlib.sha256(
        encode([exam_id, question_id]).encode("utf-8")
    ).hexdigest()


class LearningStore:

    def __init__(self, db_path, approved_records):

        self.db_path = Path(db_path)

        self.db_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        self.catalog = {}

        for record in release_questions(
            approved_records
        ):

            q = record["question"]

            key = question_key(
                record["exam_id"],
                q["question_id"]
            )

            if key in self.catalog:
                raise ValueError("승인 문제 ID 중복")

            self.catalog[key] = json.loads(
                encode(record)
            )

        if not self.catalog:
            raise ValueError("승인 문제 없음")

        self.initialize()

    @contextmanager
    def connect(self):

        conn = sqlite3.connect(
            self.db_path,
            timeout=10
        )

        conn.row_factory = sqlite3.Row

        conn.execute("PRAGMA foreign_keys = ON")

        try:

            yield conn
            conn.commit()

        except Exception:

            conn.rollback()
            raise

        finally:

            conn.close()

    def initialize(self):

        with self.connect() as conn:

            conn.executescript("""
                CREATE TABLE IF NOT EXISTS attempts (
                    session_id TEXT PRIMARY KEY,
                    exam TEXT NOT NULL,
                    submitted_at TEXT NOT NULL,
                    total INTEGER NOT NULL,
                    correct INTEGER NOT NULL,
                    incorrect INTEGER NOT NULL,
                    unanswered INTEGER NOT NULL,
                    score REAL NOT NULL,
                    payload TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS wrong_notes (
                    note_id TEXT PRIMARY KEY,
                    exam TEXT NOT NULL,
                    topic TEXT NOT NULL,
                    question_data TEXT NOT NULL,
                    wrong_count INTEGER NOT NULL,
                    unanswered_count INTEGER NOT NULL,
                    review_count INTEGER NOT NULL,
                    review_correct INTEGER NOT NULL,
                    status TEXT NOT NULL
                        CHECK(status IN ('PENDING', 'MASTERED')),
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS review_attempts (
                    review_id TEXT PRIMARY KEY,
                    note_id TEXT NOT NULL,
                    selected_answer INTEGER NOT NULL,
                    is_correct INTEGER NOT NULL,
                    reviewed_at TEXT NOT NULL,
                    FOREIGN KEY(note_id)
                        REFERENCES wrong_notes(note_id)
                );
            """)

    def validate_result(self, result):

        required = {
            "session_id", "exam", "submitted_at",
            "total", "correct", "incorrect",
            "unanswered", "score", "details",
            "wrong_notes"
        }

        if not isinstance(result, dict):
            raise ValueError("잘못된 채점 결과")

        if not required.issubset(result):
            raise ValueError("필수 채점 필드 누락")

        details = result["details"]

        if not isinstance(details, list) or not details:
            raise ValueError("채점 상세 기록 없음")

        counts = {
            "CORRECT": 0,
            "INCORRECT": 0,
            "UNANSWERED": 0
        }

        seen = set()
        wrong_items = []

        for detail in details:

            key = question_key(
                detail["source_exam_id"],
                detail["question_id"]
            )

            if key in seen:
                raise ValueError("시험 내 문제 중복")

            seen.add(key)

            record = self.catalog.get(key)

            if not record:
                raise ValueError("미승인 문제 기록")

            q = record["question"]

            if record["exam"] != result["exam"]:
                raise ValueError("시험명 불일치")

            expected = {
                "question": q["question"],
                "options": q["options"],
                "correct_answer": q["answer"],
                "explanation": q["explanation"],
                "topic": q.get("topic", "미분류"),
                "difficulty": q.get("difficulty", "미분류")
            }

            for field, value in expected.items():

                if detail.get(field) != value:
                    raise ValueError(
                        "승인 데이터 불일치: " + field
                    )

            selected = detail["selected_answer"]

            if selected is None:

                status = "UNANSWERED"

            elif type(selected) is not int or not 1 <= selected <= len(q["options"]):

                raise ValueError("잘못된 제출 답안")

            elif selected == q["answer"]:

                status = "CORRECT"

            else:

                status = "INCORRECT"

            if detail["status"] != status:
                raise ValueError("채점 상태 불일치")

            counts[status] += 1

            if status != "CORRECT":
                wrong_items.append(detail)

        total = len(details)

        expected_counts = {
            "total": total,
            "correct": counts["CORRECT"],
            "incorrect": counts["INCORRECT"],
            "unanswered": counts["UNANSWERED"],
            "score": round(
                counts["CORRECT"] / total * 100,
                2
            )
        }

        for field, value in expected_counts.items():

            if result[field] != value:
                raise ValueError(
                    "채점 집계 불일치: " + field
                )

        if len(result["wrong_notes"]) != len(wrong_items):
            raise ValueError("오답노트 개수 불일치")

        return wrong_items

    def save_attempt(self, result):

        wrong_items = self.validate_result(result)

        payload = encode(result)

        with self.connect() as conn:

            conn.execute("BEGIN IMMEDIATE")

            existing = conn.execute(
                """
                SELECT payload
                FROM attempts
                WHERE session_id = ?
                """,
                (result["session_id"],)
            ).fetchone()

            if existing:

                if existing["payload"] != payload:
                    raise ValueError(
                        "동일 세션의 데이터 충돌"
                    )

                return False

            conn.execute(
                """
                INSERT INTO attempts
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    result["session_id"],
                    result["exam"],
                    result["submitted_at"],
                    result["total"],
                    result["correct"],
                    result["incorrect"],
                    result["unanswered"],
                    result["score"],
                    payload
                )
            )

            for detail in wrong_items:

                note_id = question_key(
                    detail["source_exam_id"],
                    detail["question_id"]
                )

                record = self.catalog[note_id]

                question_data = encode(record)

                wrong = int(
                    detail["status"] == "INCORRECT"
                )

                unanswered = int(
                    detail["status"] == "UNANSWERED"
                )

                conn.execute(
                    """
                    INSERT INTO wrong_notes
                    VALUES (?, ?, ?, ?, ?, ?, 0, 0, 'PENDING', ?)

                    ON CONFLICT(note_id) DO UPDATE SET

                        wrong_count =
                            wrong_count + excluded.wrong_count,

                        unanswered_count =
                            unanswered_count
                            + excluded.unanswered_count,

                        question_data =
                            excluded.question_data,

                        status = 'PENDING',

                        updated_at =
                            excluded.updated_at
                    """,
                    (
                        note_id,
                        result["exam"],
                        detail["topic"],
                        question_data,
                        wrong,
                        unanswered,
                        now()
                    )
                )

        return True

    def list_history(self, exam=None):

        with self.connect() as conn:

            if exam is None:

                rows = conn.execute(
                    """
                    SELECT payload FROM attempts
                    ORDER BY submitted_at, session_id
                    """
                ).fetchall()

            else:

                rows = conn.execute(
                    """
                    SELECT payload FROM attempts
                    WHERE exam = ?
                    ORDER BY submitted_at, session_id
                    """,
                    (exam,)
                ).fetchall()

        return [
            json.loads(row["payload"])
            for row in rows
        ]

    def list_notes(
        self,
        exam=None,
        status=None
    ):

        if status not in (
            None, "PENDING", "MASTERED"
        ):
            raise ValueError("잘못된 복습 상태")

        conditions = []
        params = []

        if exam is not None:

            conditions.append("exam = ?")
            params.append(exam)

        if status is not None:

            conditions.append("status = ?")
            params.append(status)

        query = "SELECT * FROM wrong_notes"

        if conditions:

            query += " WHERE " + " AND ".join(
                conditions
            )

        query += """
            ORDER BY
                wrong_count + unanswered_count DESC,
                note_id
        """

        with self.connect() as conn:

            rows = conn.execute(
                query, params
            ).fetchall()

        output = []

        for row in rows:

            item = dict(row)

            record = json.loads(
                item.pop("question_data")
            )

            item["question"] = record["question"]

            output.append(item)

        return output

    def get_review_question(self, note_id):

        with self.connect() as conn:

            row = conn.execute(
                """
                SELECT * FROM wrong_notes
                WHERE note_id = ?
                """,
                (note_id,)
            ).fetchone()

        if not row:
            raise ValueError("오답노트 없음")

        record = self.catalog.get(note_id)

        if not record:
            raise ValueError("현재 승인되지 않은 문제")

        stored = json.loads(row["question_data"])

        if stored != record:
            raise ValueError("저장 문제 변경 감지")

        q = record["question"]

        return {
            "note_id": note_id,
            "exam": record["exam"],
            "question": q["question"],
            "options": list(q["options"]),
            "topic": q.get("topic", "미분류"),
            "difficulty": q.get("difficulty", "미분류")
        }

    def submit_review(
        self,
        note_id,
        selected_answer,
        review_id=None
    ):

        if (
            type(selected_answer) is not int
            or not 1 <= selected_answer <= 5
        ):
            raise ValueError("복습 답안 범위 오류")

        self.get_review_question(note_id)

        record = self.catalog[note_id]

        q = record["question"]

        if not 1 <= selected_answer <= len(q["options"]):
            raise ValueError("복습 답안 범위 오류")

        is_correct = (
            selected_answer == q["answer"]
        )

        review_id = review_id or uuid4().hex

        status = (
            "MASTERED"
            if is_correct
            else "PENDING"
        )

        with self.connect() as conn:

            conn.execute("BEGIN IMMEDIATE")

            existing = conn.execute(
                """
                SELECT * FROM review_attempts
                WHERE review_id = ?
                """,
                (review_id,)
            ).fetchone()

            if existing:
                raise ValueError("이미 제출한 복습 기록")

            conn.execute(
                """
                INSERT INTO review_attempts
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    review_id,
                    note_id,
                    selected_answer,
                    int(is_correct),
                    now()
                )
            )

            conn.execute(
                """
                UPDATE wrong_notes SET

                    review_count = review_count + 1,

                    review_correct =
                        review_correct + ?,

                    status = ?,

                    updated_at = ?

                WHERE note_id = ?
                """,
                (
                    int(is_correct),
                    status,
                    now(),
                    note_id
                )
            )

        return {
            "review_id": review_id,
            "note_id": note_id,
            "selected_answer": selected_answer,
            "correct_answer": q["answer"],
            "is_correct": is_correct,
            "explanation": q["explanation"],
            "status": status
        }

    def statistics(self, exam=None):

        history = self.list_history(exam)

        notes = self.list_notes(exam)

        total = sum(
            r["total"] for r in history
        )

        correct = sum(
            r["correct"] for r in history
        )

        scores = [
            r["score"] for r in history
        ]

        pending = sum(
            n["status"] == "PENDING"
            for n in notes
        )

        mastered = sum(
            n["status"] == "MASTERED"
            for n in notes
        )

        topics = {}

        for result in history:

            for detail in result["details"]:

                key = detail["topic"]

                item = topics.setdefault(
                    key,
                    {"total": 0, "correct": 0}
                )

                item["total"] += 1

                item["correct"] += int(
                    detail["status"] == "CORRECT"
                )

        for item in topics.values():

            item["accuracy"] = round(
                item["correct"]
                / item["total"] * 100,
                2
            )

        return {
            "attempts": len(history),
            "total_questions": total,
            "correct": correct,
            "incorrect": sum(
                r["incorrect"] for r in history
            ),
            "unanswered": sum(
                r["unanswered"] for r in history
            ),
            "average_score": (
                round(sum(scores) / len(scores), 2)
                if scores else 0.0
            ),
            "best_score": max(scores, default=0.0),
            "accuracy": (
                round(correct / total * 100, 2)
                if total else 0.0
            ),
            "unique_wrong_notes": len(notes),
            "pending_notes": pending,
            "mastered_notes": mastered,
            "review_attempts": sum(
                n["review_count"] for n in notes
            ),
            "review_correct": sum(
                n["review_correct"] for n in notes
            ),
            "mastery_rate": (
                round(mastered / len(notes) * 100, 2)
                if notes else 0.0
            ),
            "topic_stats": topics
        }
