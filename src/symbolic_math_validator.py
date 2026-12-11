
import ast
import re
import sympy as sp

x = sp.Symbol("x")


def safe_expression(expression):

    expression = expression.strip()
    expression = expression.replace("−", "-")
    expression = expression.replace("^", "**")

    if len(expression) > 150:
        raise ValueError("Expression too long")

    if not re.fullmatch(
        r"[0-9x+\-*/().\s]+", expression
    ):
        raise ValueError("Unsupported expression")

    tree = ast.parse(expression, mode="eval")

    def convert(node):

        if isinstance(node, ast.Constant):
            if type(node.value) is not int:
                raise ValueError("Integer only")

            if abs(node.value) > 1000000:
                raise ValueError("Constant too large")

            return sp.Integer(node.value)

        if isinstance(node, ast.Name):
            if node.id == "x":
                return x
            raise ValueError("Unknown variable")

        if isinstance(node, ast.UnaryOp):
            value = convert(node.operand)

            if isinstance(node.op, ast.USub):
                return -value

            if isinstance(node.op, ast.UAdd):
                return value

        if isinstance(node, ast.BinOp):

            left = convert(node.left)
            right = convert(node.right)

            if isinstance(node.op, ast.Add):
                return left + right

            if isinstance(node.op, ast.Sub):
                return left - right

            if isinstance(node.op, ast.Mult):
                return left * right

            if isinstance(node.op, ast.Div):
                if right == 0:
                    raise ValueError("Division by zero")
                return left / right

            if isinstance(node.op, ast.Pow):
                if not isinstance(node.right, ast.Constant):
                    raise ValueError("Unsupported exponent")

                if type(node.right.value) is not int:
                    raise ValueError("Unsupported exponent")

                if not 0 <= node.right.value <= 6:
                    raise ValueError("Exponent out of range")

                return left ** right

        raise ValueError("Unsupported syntax")

    if len(list(ast.walk(tree))) > 80:
        raise ValueError("Expression too complex")


    def estimate(node):
        if isinstance(node, ast.Constant):
            if type(node.value) is not int:
                raise ValueError("Invalid constant")
            return 0, max(1, abs(node.value).bit_length())

        if isinstance(node, ast.Name):
            return 1, 1

        if isinstance(node, ast.UnaryOp):
            return estimate(node.operand)

        if isinstance(node, ast.BinOp):
            d1, b1 = estimate(node.left)
            d2, b2 = estimate(node.right)

            if isinstance(node.op, ast.Pow):
                if not isinstance(node.right, ast.Constant):
                    raise ValueError("Invalid exponent")
                n = node.right.value
                if type(n) is not int or not 0 <= n <= 6:
                    raise ValueError("Invalid exponent")
                degree = d1 * n
                bits = b1 * n
            else:
                degree = d1 + d2
                bits = b1 + b2 + 2

            if degree > 12 or bits > 256:
                raise ValueError("Resource limit exceeded")

            return degree, bits

        raise ValueError("Unsupported syntax")

    estimate(tree.body)

    result = convert(tree.body)

    if result.has(sp.zoo, sp.nan, sp.oo, -sp.oo):
        raise ValueError("Invalid expression")

    numerator, denominator = sp.fraction(
        sp.cancel(result)
    )

    for part in (numerator, denominator):
        poly = sp.Poly(part, x)

        if poly.degree() > 12:
            raise ValueError("Degree too large")

    return result


def numeric_option(value):

    value = str(value).strip()

    if len(value) > 40:
        raise ValueError("Option too long")

    if not re.fullmatch(
        r"[+-]?\d+(?:/\d+|\.\d+)?", value
    ):
        raise ValueError("Unsupported numeric option")

    return sp.Rational(value)


def verify_limit(expression, target, options, answer):

    result = {
        "status": "UNSUPPORTED",
        "actual_value": None,
        "matched_options": [],
        "original_answer": answer,
        "correct_answer": None,
        "release_approved": False
    }

    try:
        if not isinstance(options, list):
            return result

        if len(options) != 5:
            return result

        if type(answer) is not int or not 1 <= answer <= 5:
            return result

        expr = safe_expression(expression)
        point = numeric_option(target)

        left = sp.limit(expr, x, point, dir="-")
        right = sp.limit(expr, x, point, dir="+")

        if left != right:
            result["status"] = "LIMIT_NOT_EXIST"
            return result

        if left.is_finite is not True:
            result["status"] = "NON_FINITE_LIMIT"
            return result

        values = [numeric_option(v) for v in options]

        matches = [
            i for i, value in enumerate(values, 1)
            if sp.simplify(value - left) == 0
        ]

        result["actual_value"] = str(left)
        result["matched_options"] = matches

        if len(matches) == 0:
            result["status"] = "NO_CORRECT_OPTION"

        elif len(matches) > 1:
            result["status"] = "MULTIPLE_CORRECT_OPTIONS"

        else:
            result["correct_answer"] = matches[0]

            if answer == matches[0]:
                result["status"] = "VERIFIED"
            else:
                result["status"] = "WRONG_ANSWER_INDEX"

        return result

    except Exception:
        return result



import re
import unicodedata


def extract_limit(question_text):

    if not isinstance(question_text, str):
        return None

    if len(question_text) > 3000:
        return None

    text = unicodedata.normalize(
        "NFKC", question_text
    )

    text = text.replace("−", "-")
    text = text.replace("→", "->")
    text = text.replace("×", "*")

    # 복합 조건이나 다른 극한 유형은 처리하지 않음
    if re.search(
        r"모든 실수|부등식|조임정리|"
        r"구간|연속이|미분|좌극한|우극한|"
        r"단,|단，|단\s|제외|"
        r"상수\s*[a-z]|매개변수",
        text
    ):
        return None

    if len(re.findall(r"\blim\b|lim_", text)) != 1:
        return None

    # 지원하는 명시적 함수 정의만 추출
    pattern = (
        r"함수\s*f\s*\(\s*x\s*\)\s*"
        r"(?:가|는)\s*"
        r"f\s*\(\s*x\s*\)\s*=\s*"
        r"([0-9x+\-*/^().\s]+?)"
        r"\s*(?:로|으로)\s*정의될\s*때\s*,?\s*"
        r"lim\s*_?\s*"
        r"(?:\{\s*|\(\s*)?"
        r"x\s*->\s*"
        r"([+-]?\d+(?:/\d+|\.\d+)?)"
        r"\s*(?:\}|\))?\s*"
        r"f\s*\(\s*x\s*\)\s*"
        r"(?:의\s*)?값은\s*\??"
    )

    match = re.fullmatch(
        pattern, text.strip()
    )

    if not match:
        return None

    expression = match.group(1).strip()
    target = match.group(2).strip()

    # 제한된 암시적 곱셈 표기 지원
    expression = re.sub(
        r"(?<=\d)x", "*x", expression
    )

    return {
        "expression": expression,
        "target": target
    }


def inspect_symbolic_question(question):

    if not isinstance(question, dict):
        return {
            "status": "UNSUPPORTED",
            "release_approved": False
        }

    extracted = extract_limit(
        question.get("question", "")
    )

    if extracted is None:
        return {
            "status": "UNSUPPORTED",
            "release_approved": False
        }

    result = verify_limit(
        extracted["expression"],
        extracted["target"],
        question.get("options", []),
        question.get("answer")
    )

    result["extracted"] = extracted
    result["method"] = "symbolic_rational_limit"

    return result
