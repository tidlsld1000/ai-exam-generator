
import os
import sys
import json

from pathlib import Path
from uuid import uuid4

import streamlit as st
import pandas as pd

ROOT = Path(__file__).resolve().parent

sys.path.insert(0, str(ROOT / "src"))

from grading_engine import ExamGradingEngine
from learning_store import LearningStore
from file_loader import extract_documents
from web_exam_service import WebExamService
from question_bank_v2 import QuestionBankV2
from quality_gate import question_fingerprint


st.set_page_config(
    page_title="AI Exam Generator",
    page_icon="🎓",
    layout="wide"
)


def read_json(path):

    return json.loads(
        path.read_text(encoding="utf-8")
    )


bank = QuestionBankV2(ROOT)
approved = bank.all_approved()

catalog_signature = tuple(
    (
        r["exam_id"],
        r["question"]["question_id"],
        question_fingerprint(r["question"])
    )
    for r in approved
)

db_path = Path(
    os.environ.get(
        "AI_EXAM_DB_PATH",
        str(ROOT / "data/learning/learning.sqlite3")
    )
)

store = LearningStore(
    db_path,
    approved
)

if (
    "grader" not in st.session_state
    or (
        st.session_state.get("active_exam") is None
        and st.session_state.get("catalog_signature")
        != catalog_signature
    )
):

    st.session_state.grader = (
        ExamGradingEngine(approved)
    )

    st.session_state.catalog_signature = catalog_signature

grader = st.session_state.grader

if "active_exam" not in st.session_state:

    st.session_state.active_exam = None

if "exam_result" not in st.session_state:

    st.session_state.exam_result = None

if "review_result" not in st.session_state:

    st.session_state.review_result = None

if "review_token" not in st.session_state:

    st.session_state.review_token = uuid4().hex


st.sidebar.title("AI Exam Generator")

st.sidebar.caption("V1.1.1 | AI 시험 학습 플랫폼")
st.sidebar.success("자동 모델 전환 활성화")
st.sidebar.caption("기본 모델: Gemini 3.5 Flash")
st.sidebar.caption("대체 모델: Gemini Flash Lite")
st.sidebar.caption(
    "429 또는 503 오류 발생 시 자동 전환합니다."
)
st.sidebar.caption(
    "무료 할당량 내 사용을 권장하며 "
    "두 모델 모두 제한되면 출제를 중단합니다."
)

menu = st.sidebar.radio(
    "메뉴",
    [
        "홈",
        "AI 문제 생성",
        "참고 자료",
        "문제 검토 및 승인",
        "시험 응시",
        "오답노트",
        "학습 통계",
        "시스템 정보"
    ],
    key="navigation"
)

st.sidebar.divider()

st.sidebar.caption(
    "공식 기출문제가 아닌 AI 학습용 문제를 제공합니다."
)


# ==================================================
# 홈
# ==================================================

if menu == "홈":

    st.title("AI Exam Generator")

    st.subheader(
        "AI 기반 맞춤형 시험 학습 플랫폼"
    )

    st.write(
        "시험 문제 생성부터 자동 채점, "
        "오답 복습, 학습 통계까지 지원합니다."
    )

    stats = store.statistics()

    c1, c2, c3, c4 = st.columns(4)

    c1.metric(
        "승인 문제",
        sum(grader.available_exams().values())
    )

    c2.metric(
        "누적 응시",
        stats["attempts"]
    )

    c3.metric(
        "평균 점수",
        f'{stats["average_score"]}점'
    )

    c4.metric(
        "복습 대기",
        stats["pending_notes"]
    )

    st.divider()

    st.subheader("서비스 이용 방법")

    st.markdown("""
    1. 시험명과 과목을 설정합니다.
    2. 참고 자료를 준비합니다.
    3. AI 문제를 생성하고 품질을 검토합니다.
    4. 승인된 문제로 시험에 응시합니다.
    5. 오답노트와 학습 통계를 확인합니다.
    """)

    st.info(
        "기존 검증 문제와 사용자 검토를 완료한 "
        "AI 학습용 문제로 시험에 응시할 수 있습니다."
    )


# ==================================================
# AI 문제 생성
# ==================================================


elif menu == "AI 문제 생성":

    st.title("AI 맞춤형 문제 생성")

    st.caption(
        "AI 예상문제 생성 및 품질 심사"
    )

    with st.form("generation_form_v2"):

        exam = st.text_input(
            "시험명",
            placeholder="정보처리기사"
        )

        subject = st.text_input(
            "과목명",
            placeholder="자료구조"
        )

        topic = st.text_input(
            "세부 주제"
        )

        difficulty = st.selectbox(
            "난이도",
            ["하", "중", "상"],
            index=1
        )

        count = st.slider(
            "문제 수", 1, 20, 3
        )

        question_type = st.selectbox(
            "출제 유형",
            ["변형유형", "신유형", "혼합유형"],
            index=2
        )

        use_rag = st.checkbox(
            "RAG 참고 자료 활용",
            value=True
        )

        allow_general = st.checkbox(
            "참고 자료가 없으면 일반 출제 허용",
            value=True
        )

        retry = st.checkbox(
            "오류 발생 시 최대 1회 재생성",
            value=False
        )

        submitted = st.form_submit_button(
            "AI 문제 생성 및 검증",
            type="primary"
        )

    st.caption(
        "정상 출제 및 검증: 최대 2회 | "
        "모델 자동 전환 포함: 최대 3회 | "
        "재생성 포함: 최대 5회 "
        "(실패한 요청 포함)"
    )

    if submitted:

        st.session_state.web_generation = None

        try:

            service = WebExamService(ROOT)

            request = {
                "exam": exam,
                "subject": subject,
                "topic": topic,
                "difficulty": difficulty,
                "count": count,
                "question_type": question_type,
                "use_rag": use_rag,
                "allow_general": allow_general
            }

            prepared = service.prepare(request)

            st.write(
                "출제 방식:",
                prepared["mode"]
            )

            st.write(
                "참고 문서:",
                prepared["reference_count"]
            )

            with st.spinner(
                "AI 문제 생성 및 품질 검사 중..."
            ):

                output = service.generate(
                    request,
                    max_regeneration=int(retry)
                )

            st.session_state.web_generation = output

            try:

                registered = bank.import_batch(output)

                st.success(
                    f"신규 검토 대상 {registered}개 등록"
                )

            except Exception as registration_error:

                st.warning(
                    "생성 결과는 저장되었지만 문제은행 등록 실패: "
                    + str(registration_error)
                )

            st.success(
                "문제 생성 및 품질 심사 완료"
            )

        except Exception as e:

            error_code = getattr(e, "code", None)
            error_status = getattr(e, "status", None)

            safe_code = str(error_code or "UNKNOWN")
            if not (safe_code.isascii() and safe_code.isdigit() and len(safe_code) == 3):
                safe_code = "UNKNOWN"

            allowed_statuses = {
                "INVALID_ARGUMENT",
                "UNAUTHENTICATED",
                "PERMISSION_DENIED",
                "NOT_FOUND",
                "RESOURCE_EXHAUSTED",
                "DEADLINE_EXCEEDED",
                "INTERNAL",
                "UNAVAILABLE",
                "FAILED_PRECONDITION",
                "CANCELLED",
                "UNKNOWN"
            }

            safe_status = str(error_status or "UNKNOWN")
            if safe_status not in allowed_statuses:
                safe_status = "UNKNOWN"

            st.error(
                f"문제 생성 실패: {type(e).__name__}"
            )
            st.info(
                f"API 오류 코드: {safe_code} | "
                f"API 오류 상태: {safe_status}"
            )

            error_guidance = {
                "400": "API 요청 형식 확인 필요",
                "401": "API 인증 설정 확인 필요",
                "403": "API 접근 권한 확인 필요",
                "404": "모델 접근 가능 여부 확인 필요",
                "429": "모델별 또는 프로젝트 API 할당량을 확인하세요. 자동 전환 후에도 실패하면 나중에 다시 시도하세요.",
                "500": "Gemini 서버 내부 오류",
                "503": "Gemini 서비스 일시적 장애 가능성",
                "504": "API 응답 시간 초과 가능성"
            }

            st.warning(error_guidance.get(
                safe_code,
                "상세 오류 원인 추가 확인 필요"
            ))

            if isinstance(e, ValueError):
                st.warning(str(e))

    output = st.session_state.get(
        "web_generation"
    )

    if output:

        c1, c2, c3 = st.columns(3)

        c1.metric(
            "생성 문제",
            output["question_count"]
        )

        c2.metric(
            "출제 승인",
            output["approved_count"]
        )

        c3.metric(
            "API 요청",
            output["api_calls"]
        )

        routing = output.get("model_routing") or {}

        if routing:

            st.markdown("#### AI 모델 사용 정보")

            model_labels = {
                "models/gemini-3.5-flash": "Gemini 3.5 Flash",
                "models/gemini-flash-lite-latest": "Gemini Flash Lite"
            }

            def display_model(model):

                if model is None:
                    return "미실행"

                return model_labels.get(model, "기타 모델")

            events = routing.get("events", [])

            fallback_events = [
                event for event in events
                if event.get("status") == "FAILED"
                and event.get("code") in (429, 503)
                and event.get("model")
                    == routing.get("primary_model")
            ]

            fallback_attempted = any(
                event.get("model")
                    == routing.get("fallback_model")
                for event in events
            )

            st.caption(
                "최초 출제 모델: "
                + display_model(output.get("model"))
            )

            st.caption(
                "최초 검증 모델: "
                + display_model(output.get("review_model"))
            )

            st.caption(
                f'API 호출 예산: {output.get("api_calls", 0)}'
                f' / {output.get("api_limit", 0)}회'
            )

            if fallback_events and fallback_attempted:

                code = fallback_events[0].get("code")

                reason = (
                    "사용 한도 초과"
                    if code == 429
                    else "서비스 이용 불가"
                )

                st.warning(
                    f"기본 모델 오류({code}: {reason})로 "
                    "대체 모델 호출을 시도했습니다."
                )

            elif fallback_events:

                st.warning(
                    "기본 모델 오류가 발생했으나 "
                    "대체 모델 호출은 실행되지 않았습니다."
                )

            else:

                st.caption("모델 자동 전환 없음")

            with st.expander("API 호출 상세 기록"):

                for event in events:

                    stage = {
                        "generation": "문제 생성",
                        "review": "정답 검증"
                    }.get(event.get("stage"), "기타")

                    status = {
                        "SUCCESS": "응답 수신",
                        "FAILED": "실패",
                        "STARTED": "요청 시작"
                    }.get(event.get("status"), "기타")

                    code = event.get("code")

                    code_text = (
                        f" | 오류 코드: {code}"
                        if type(code) is int
                        and 100 <= code <= 599
                        else ""
                    )

                    st.text(
                        f'{event.get("attempt", 0)}회 | '
                        f'{stage} | '
                        f'{display_model(event.get("model"))} | '
                        f'{status}{code_text}'
                    )

                for index, item in enumerate(
                    output.get("rounds", []), 1
                ):

                    exam_info = item.get("exam", {})

                    st.caption(
                        f"{index}차 출제: "
                        + display_model(exam_info.get("model"))
                        + " | 검증: "
                        + display_model(
                            exam_info.get("review_model")
                        )
                    )

            if any(
                error in {
                    "REGENERATION_ROUTING_UNAVAILABLE",
                    "REGENERATION_API_UNAVAILABLE"
                }
                for error in output.get("recovery_errors", [])
            ):

                st.warning(
                    "재생성 중 모델 사용 제한이 발생했습니다. "
                    "기존 검증 결과를 유지합니다."
                )

            st.caption(
                "AI 응답 수신 성공은 정답의 정확성이나 "
                "최종 품질 승인을 보장하지 않습니다."
            )

        st.warning(
            "아래 내용은 품질 검토용 초안입니다. "
            "검증 근거가 부족한 문제는 "
            "정식 시험에 자동 등록되지 않습니다."
        )

        for i, record in enumerate(
            output["records"], 1
        ):

            q = record["question"]

            with st.expander(
                f'문제 {i} | '
                + record["decision"]["status"]
            ):

                st.write(q["question"])

                for n, option in enumerate(
                    q["options"], 1
                ):

                    st.write(f"{n}. {option}")

                st.write(
                    "AI 제안 정답:",
                    q["answer"]
                )

                st.write(
                    "AI 해설:",
                    q["explanation"]
                )

                st.write(
                    "출제 유형:",
                    q["question_type"]
                )

                st.write(
                    "품질 심사:",
                    record["decision"]["reason"]
                )

                st.json(
                    record["rule_review"]
                )

                if record["independent_review"]:

                    st.json(
                        record["independent_review"]
                    )

        st.download_button(
            "생성 및 검토 결과 JSON 다운로드",
            data=json.dumps(
                output,
                ensure_ascii=False,
                indent=2
            ),
            file_name="ai_generated_review.json",
            mime="application/json"
        )



elif menu == "참고 자료":

    st.title("참고 자료 및 RAG 관리")

    st.caption(
        "사용 권한이 있는 자료만 업로드하세요."
    )

    service = WebExamService(ROOT)

    stats = service.document_statistics()

    c1, c2, c3 = st.columns(3)

    c1.metric(
        "전체 참고 문서",
        stats["documents"]
    )

    c2.metric(
        "사용자 업로드 문서",
        stats["uploaded"]
    )

    c3.metric(
        "검증된 공식 자료",
        stats["official_verified"]
    )

    exam = st.text_input(
        "자료의 시험명",
        key="upload_exam_v2"
    )

    subject = st.text_input(
        "자료의 과목명",
        key="upload_subject_v2"
    )

    uploaded = st.file_uploader(
        "참고 자료 선택",
        type=["pdf", "txt", "csv", "json"],
        accept_multiple_files=True
    )

    if st.button(
        "자료 저장 및 RAG 갱신",
        type="primary"
    ):

        try:

            result = service.import_files(
                [
                    (file.name, file.getvalue())
                    for file in (uploaded or [])
                ],
                exam,
                subject
            )

            st.session_state.upload_result = result

            st.rerun()

        except Exception as e:

            st.error(str(e))

    if st.session_state.get("upload_result"):

        st.success("참고 자료 저장 완료")

        st.json(
            st.session_state.upload_result
        )

    st.subheader("RAG 검색 테스트")

    query = st.text_input(
        "검색할 개념"
    )

    if st.button("참고 자료 검색"):

        try:

            matches = service.rag.search(
                query=query,
                exam_name=exam,
                topic=subject or None,
                top_k=5
            )

            if not matches:

                st.info("관련 참고 자료 없음")

            for document in matches:

                with st.expander(
                    document["source"]
                ):

                    st.write(
                        document["document"]
                    )

                    st.write(
                        "검색 유사도:",
                        document["similarity"]
                    )

        except Exception as e:

            st.error(str(e))

    st.caption(
        "파일당 최대 20MB. "
        "스캔 이미지 PDF는 OCR 미지원. "
        "업로드 자료는 공식 기출 여부를 "
        "자동 인증하지 않습니다."
    )



elif menu == "문제 검토 및 승인":

    st.title("문제은행 검토 및 승인")

    st.warning(
        "AI 정답이 일치하더라도 정확성을 보장하지 않습니다. "
        "공식 교재나 신뢰할 수 있는 자료로 직접 검토하세요."
    )

    st.caption(
        "개인 학습용 검토 기능입니다. "
        "검토자 이름은 본인 입력 정보이며 인증된 신원이 아닙니다."
    )

    bank_stats = bank.statistics()

    candidates = bank.list_candidates()

    approved_keys = {
        (
            r["exam_id"],
            r["question"]["question_id"]
        )
        for r in bank.all_approved()
    }

    pending = [
        r for r in candidates
        if (
            r["exam_id"],
            r["question"]["question_id"]
        ) not in approved_keys
    ]

    eligible = [
        r for r in pending
        if r["decision"]["status"] == "QUARANTINED"
    ]

    blocked = [
        r for r in pending
        if r["decision"]["status"] != "QUARANTINED"
    ]

    c1, c2, c3, c4 = st.columns(4)

    c1.metric(
        "기존 승인",
        bank_stats["base_approved"]
    )

    c2.metric(
        "신규 승인",
        bank_stats["new_approved"]
    )

    c3.metric(
        "검토 대기",
        len(eligible)
    )

    c4.metric(
        "재생성 대상",
        len(blocked)
    )

    if st.session_state.get("bank_approval_message"):

        st.success(
            st.session_state.pop(
                "bank_approval_message"
            )
        )

    output = st.session_state.get("web_generation")

    if output and st.button("최근 생성 결과 다시 등록"):

        try:

            added = bank.import_batch(output)

            st.session_state.bank_approval_message = (
                f"신규 검토 대상 {added}개 등록"
            )

            st.rerun()

        except Exception as e:

            st.error(str(e))

    st.subheader("검토 대상 문제")

    if not eligible:

        st.info("검토 대기 문제가 없습니다.")

    else:

        mapping = {
            (
                r["exam_id"]
                + ":"
                + r["question"]["question_id"]
            ): r
            for r in eligible
        }

        selected_key = st.selectbox(
            "검토할 문제",
            list(mapping),
            format_func=lambda key: (
                mapping[key]["exam"]
                + " | "
                + mapping[key]["question"]["question_id"]
                + " | "
                + mapping[key]["question"]["question"][:70]
            ),
            key="bank_candidate_selection"
        )

        record = mapping[selected_key]
        q = record["question"]

        st.subheader(q["question"])

        for n, option in enumerate(q["options"], 1):

            st.write(f"{n}. {option}")

        st.write("시험:", record["exam"])
        st.write("주제:", q["topic"])
        st.write("난이도:", q["difficulty"])
        st.write("출제 유형:", q["question_type"])

        with st.expander("AI 정답 및 해설 확인"):

            st.write("AI 제안 정답:", q["answer"])
            st.write("AI 해설:", q["explanation"])

        with st.expander("독립 검증 및 품질 심사"):

            st.json(record.get("rule_review"))
            st.json(record.get("independent_review"))
            st.json(record.get("decision"))

        with st.expander("참고 자료 확인"):

            st.json(record.get("reference_context"))
            st.write("참고 문서 ID:", q["source_ids"])

            try:

                from question_bank_v2 import (
                    load_reference_registry
                )

                registry = load_reference_registry(ROOT)

                for doc in registry:

                    if doc["id"] in q["source_ids"]:

                        st.write(
                            doc["id"],
                            doc.get("source", "")
                        )

                        st.write(doc["document"])

            except Exception as e:

                st.error(str(e))

        with st.form("bank_approval_" + selected_key):

            reviewed_answer = st.radio(
                "직접 검토한 정답",
                list(range(1, len(q['options']) + 1)),
                index=None
            )

            content_verified = st.checkbox(
                "문제 내용과 선택지의 정확성을 확인했습니다."
            )

            explanation_verified = st.checkbox(
                "정답과 해설의 정확성을 확인했습니다."
            )

            reviewer = st.text_input("검토자 이름")

            review_details = st.text_area(
                "검토 근거",
                placeholder=(
                    "참고 교재, 개념, 계산 과정 등 "
                    "구체적인 근거를 20자 이상 입력하세요."
                )
            )

            submitted = st.form_submit_button(
                "검토 완료 및 출제 승인",
                type="primary"
            )

        if submitted:

            try:

                if reviewed_answer is None:
                    raise ValueError("정답을 선택하세요.")

                bank.approve(
                    exam_id=record["exam_id"],
                    question_id=q["question_id"],
                    reviewed_answer=reviewed_answer,
                    explanation_verified=explanation_verified,
                    reviewer=reviewer,
                    review_details=review_details,
                    content_verified=content_verified
                )

                st.session_state.bank_approval_message = (
                    "문제 승인 완료. 다음 시험부터 반영됩니다."
                )

                st.rerun()

            except Exception as e:

                st.error(str(e))

    if blocked:

        st.subheader("재생성 필요 문제")

        for record in blocked:

            with st.expander(
                record["question"]["question"][:100]
            ):

                st.write(record["decision"]["reason"])

                st.caption(
                    "품질 검사 미통과 문제는 승인할 수 없습니다."
                )

    st.subheader("신규 승인 문제")

    new_records = bank.list_new()

    if not new_records:

        st.info("신규 승인 문제가 없습니다.")

    for record in new_records:

        q = record["question"]

        with st.expander(
            record["exam"] + " | " + q["question"][:70]
        ):

            st.write(q["question"])

            st.write(
                "검토자:",
                record["decision"]["trusted_evidence"]["reviewer"]
            )

            st.caption("사용자 검토 완료 AI 학습용 문제")


elif menu == "시험 응시":

    st.title("시험 응시")

    available = grader.available_exams()

    if st.session_state.active_exam is None:

        exam = st.selectbox(
            "응시할 시험",
            list(available),
            key="exam_selection"
        )

        count = st.number_input(
            "응시 문제 수",
            min_value=1,
            max_value=available[exam],
            value=available[exam],
            step=1,
            key=f"count_{exam}"
        )

        if st.button(
            "시험 시작",
            type="primary"
        ):

            st.session_state.active_exam = (
                grader.start_exam(
                    exam,
                    int(count)
                )
            )

            st.session_state.exam_result = None

            st.rerun()

    session = st.session_state.active_exam

    result = st.session_state.exam_result

    if session and result is None:

        st.subheader(session["exam"])

        st.caption(
            f'전체 {session["question_count"]}문제'
        )

        with st.form("exam_form"):

            answers = {}

            for i, q in enumerate(
                session["questions"], 1
            ):

                st.markdown(
                    f'**문제 {i}. {q["question"]}**'
                )

                selected = st.radio(
                    "답안 선택",
                    options=list(range(len(q['options']) + 1)),
                    format_func=lambda n, q=q: (
                        "미응답"
                        if n == 0
                        else f'{n}. {q["options"][n-1]}'
                    ),
                    key=(
                        session["session_id"]
                        + q["item_id"]
                    ),
                    label_visibility="collapsed"
                )

                if selected != 0:

                    answers[q["item_id"]] = selected

                st.divider()

            submit = st.form_submit_button(
                "시험 제출 및 채점",
                type="primary"
            )

        if submit:

            result = grader.submit_exam(
                session["session_id"],
                answers
            )

            st.session_state.exam_result = result

            st.rerun()

    result = st.session_state.exam_result

    if result is not None:

        try:

            store.save_attempt(result)

            st.success("학습 기록 저장 완료")

        except Exception as e:

            st.error(
                f"학습 기록 저장 실패: {e}"
            )

        st.subheader("시험 결과")

        c1, c2, c3, c4 = st.columns(4)

        c1.metric(
            "점수",
            f'{result["score"]}점'
        )

        c2.metric(
            "정답",
            result["correct"]
        )

        c3.metric(
            "오답",
            result["incorrect"]
        )

        c4.metric(
            "미응답",
            result["unanswered"]
        )

        for detail in result["details"]:

            with st.expander(
                detail["status"]
                + " | "
                + detail["question"]
            ):

                st.write(
                    "선택 답안:",
                    detail["selected_answer"]
                )

                st.write(
                    "정답:",
                    detail["correct_answer"]
                )

                st.write(
                    "해설:",
                    detail["explanation"]
                )

        if st.button("새 시험 시작"):

            st.session_state.active_exam = None
            st.session_state.exam_result = None

            st.rerun()


# ==================================================
# 오답노트
# ==================================================

elif menu == "오답노트":

    st.title("오답노트 및 복습")

    stats = store.statistics()

    c1, c2, c3 = st.columns(3)

    c1.metric(
        "고유 오답",
        stats["unique_wrong_notes"]
    )

    c2.metric(
        "복습 대기",
        stats["pending_notes"]
    )

    c3.metric(
        "복습 완료",
        stats["mastered_notes"]
    )

    status = st.selectbox(
        "복습 상태",
        ["전체", "PENDING", "MASTERED"]
    )

    notes = store.list_notes(
        status=None if status == "전체" else status
    )

    if not notes:

        st.info("저장된 오답노트가 없습니다.")

    else:

        mapping = {
            n["note_id"]: n
            for n in notes
        }

        note_id = st.selectbox(
            "복습할 문제",
            list(mapping),
            format_func=lambda key: (
                mapping[key]["exam"]
                + " | "
                + mapping[key]["question"]["question"][:70]
            )
        )

        try:

            q = store.get_review_question(note_id)

            st.subheader(q["question"])

            with st.form(
                "review_form_" + note_id
            ):

                answer = st.radio(
                    "복습 답안",
                    list(range(1, len(q['options']) + 1)),
                    index=None,
                    format_func=lambda n: (
                        f'{n}. {q["options"][n-1]}'
                    )
                )

                submitted = st.form_submit_button(
                    "복습 답안 제출"
                )

            if submitted:

                if answer is None:

                    st.warning("답안을 선택하세요.")

                else:

                    review = store.submit_review(
                        note_id,
                        answer,
                        st.session_state.review_token
                    )

                    st.session_state.review_result = review

                    st.session_state.review_token = (
                        uuid4().hex
                    )

                    st.rerun()

        except ValueError as e:

            st.error(str(e))

    review = st.session_state.review_result

    if review is not None:

        if review["is_correct"]:

            st.success("정답입니다. 복습 완료!")

        else:

            st.error("오답입니다. 다시 복습하세요.")

        st.write(
            "정답:",
            review["correct_answer"]
        )

        st.write(
            "해설:",
            review["explanation"]
        )

        if st.button("복습 결과 닫기"):

            st.session_state.review_result = None

            st.rerun()


# ==================================================
# 학습 통계
# ==================================================

elif menu == "학습 통계":

    st.title("학습 성취도 분석")

    history = store.list_history()

    exams = sorted({
        r["exam"]
        for r in history
    })

    selected = st.selectbox(
        "분석할 시험",
        ["전체"] + exams
    )

    exam_filter = (
        None if selected == "전체" else selected
    )

    stats = store.statistics(exam_filter)

    history = store.list_history(exam_filter)

    c1, c2, c3, c4 = st.columns(4)

    c1.metric(
        "응시 횟수",
        stats["attempts"]
    )

    c2.metric(
        "평균 점수",
        f'{stats["average_score"]}점'
    )

    c3.metric(
        "최고 점수",
        f'{stats["best_score"]}점'
    )

    c4.metric(
        "누적 정답률",
        f'{stats["accuracy"]}%'
    )

    st.progress(
        stats["mastery_rate"] / 100,
        text=(
            f'복습 완료율: '
            f'{stats["mastery_rate"]}%'
        )
    )

    if not history:

        st.info("아직 응시 기록이 없습니다.")

    else:

        st.subheader("시험 점수 변화")

        df = pd.DataFrame([
            {
                "응시": i,
                "점수": r["score"]
            }
            for i, r in enumerate(history, 1)
        ])

        st.line_chart(
            df.set_index("응시")
        )

        st.subheader("주제별 정답률")

        topics = pd.DataFrame([
            {
                "주제": topic,
                "전체 문제": item["total"],
                "정답": item["correct"],
                "정답률": item["accuracy"]
            }
            for topic, item
            in stats["topic_stats"].items()
        ])

        if not topics.empty:

            st.dataframe(
                topics,
                hide_index=True
            )

            st.bar_chart(
                topics.set_index("주제")["정답률"]
            )

        st.subheader("응시 기록")

        st.dataframe(
            pd.DataFrame([
                {
                    "시험": r["exam"],
                    "점수": r["score"],
                    "정답": r["correct"],
                    "오답": r["incorrect"],
                    "미응답": r["unanswered"],
                    "응시 시각": r["submitted_at"]
                }
                for r in history
            ]),
            hide_index=True
        )


# ==================================================
# 시스템 정보
# ==================================================

elif menu == "시스템 정보":

    st.title("시스템 정보")

    config = read_json(
        ROOT / "model_config.json"
    )

    st.write(
        "프로젝트 버전: V1.1.1"
    )

    st.write(
        "AI 모델:",
        config["model"]
    )

    st.write(
        "검색 엔진: TF-IDF + FAISS"
    )

    st.write(
        "학습 데이터베이스: SQLite"
    )

    st.write(
        "웹 프레임워크: Streamlit"
    )

    st.subheader("출제 가능 문제")

    st.json(
        grader.available_exams()
    )

    st.subheader("개발 검증 현황")

    reports = []

    for path in sorted(
        (ROOT / "logs").glob("step_*_report.json")
    ):

        report = read_json(path)

        reports.append({
            "단계": report.get("step", path.stem),
            "상태": report.get("status", "UNKNOWN"),
            "PASS": report.get("passed", 0),
            "FAIL": report.get("failed", 0)
        })

    if reports:

        st.dataframe(
            pd.DataFrame(reports),
            hide_index=True
        )

    st.warning(
        "AI 생성 문제의 정확성을 완전히 보장할 수 없습니다. "
        "공식 교재 및 신뢰할 수 있는 자료와 함께 활용하세요."
    )
