
import re

from exam_generator import (
    ExamGenerator,
    ExamRequest,
    GeneratedQuestion,
    normalize
)


class ExamGeneratorV2(ExamGenerator):

    @staticmethod
    def clean_option(text, position):

        text = str(text).strip()

        pattern = (
            rf"^\s*{position}[.)]\s+"
        )

        return re.sub(
            pattern,
            "",
            text,
            count=1
        ).strip()

    def build_prompt(self, prepared):

        prompt = super().build_prompt(
            prepared
        )

        return prompt + """

추가 품질 규칙:

1. 선택지 문자열에 번호를 붙이지 않는다.
2. 선택지 자체의 내용만 작성한다.
3. 문제를 작성한 뒤 직접 다시 풀어본다.
4. 계산 및 연산 결과를 단계별로 확인한다.
5. 해설의 결론과 정답 번호가 일치해야 한다.
6. 복수 정답이 발생하지 않도록 확인한다.
7. 일반 출제는 공식 기출문제가 아닌
   AI 자체 생성 예상문제이다.
8. 최신 법령이나 변동 가능한 수치 등
   검증하기 어려운 사실은 피한다.
"""

    def validate(self, questions, prepared):

        # 번호 정제 이후 기존 검증 실행
        for question in questions:

            question.options = [
                self.clean_option(option, position)
                for position, option in enumerate(
                    question.options, 1
                )
            ]

        super().validate(
            questions,
            prepared
        )

        for question in questions:

            if any(
                not option.strip()
                for option in question.options
            ):
                raise ValueError(
                    "선택지 정제 후 빈 내용 발견"
                )

            if len({
                normalize(option)
                for option in question.options
            }) != len(question.options):

                raise ValueError(
                    "선택지 정제 후 중복 발견"
                )

            if any(
                re.match(
                    r"^\s*[1-5][.)]\s+",
                    option
                )
                for option in question.options
            ):

                raise ValueError(
                    "선택지 번호 잔존"
                )

        return True

    def generate(self, request):

        output = super().generate(
            request
        )

        output["engine_version"] = "2.0"

        output["quality_status"] = (
            "STRUCTURE_VALIDATED"
        )

        output["answer_review_status"] = (
            "PENDING_INDEPENDENT_REVIEW"
        )

        if output["generation_mode"] == "GENERAL":

            output["source_notice"] = (
                "참고 자료 없이 AI가 생성한 예상문제입니다. "
                "실제 기출문제가 아닙니다."
            )

        else:

            output["source_notice"] = (
                "참고 자료 기반 AI 생성 문제입니다. "
                "실제 기출문제가 아닙니다."
            )

        return output
