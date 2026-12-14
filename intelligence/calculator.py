"""Small, safe arithmetic evaluator. It never executes arbitrary Python code."""
import ast
import math
import re


_BINARY = {
    ast.Add: lambda a, b: a + b,
    ast.Sub: lambda a, b: a - b,
    ast.Mult: lambda a, b: a * b,
    ast.Div: lambda a, b: a / b,
    ast.FloorDiv: lambda a, b: a // b,
    ast.Mod: lambda a, b: a % b,
    ast.Pow: lambda a, b: a ** b,
}
_UNARY = {ast.UAdd: lambda value: value, ast.USub: lambda value: -value}

_NUMBER_WORDS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4,
    "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
    "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
    "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "seventeen": 17, "eighteen": 18, "nineteen": 19,
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
    "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}
_NUMBER_PATTERN = re.compile(
    r"\b(?:(twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)"
    r"(?:[ -](one|two|three|four|five|six|seven|eight|nine))?"
    r"|zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|"
    r"twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen)\b"
)


def _replace_spoken_numbers(expression):
    def replace(match):
        tens, unit = match.group(1), match.group(2)
        if tens:
            return str(_NUMBER_WORDS[tens] + (_NUMBER_WORDS[unit] if unit else 0))
        return str(_NUMBER_WORDS[match.group(0)])
    return _NUMBER_PATTERN.sub(replace, expression)


def _normalize_spoken_operators(expression):
    replacements = (
        ("to the power of", " ^ "),
        ("multiplied by", " * "),
        ("divided by", " / "),
        ("plus", " + "),
        ("minus", " - "),
        ("times", " * "),
        ("over", " / "),
        ("modulo", " % "),
    )
    value = expression
    for spoken, symbol in replacements:
        value = re.sub(r"\b" + re.escape(spoken) + r"\b", symbol, value)
    return _replace_spoken_numbers(value)


def _evaluate(node, depth=0):
    if depth > 20:
        raise ValueError("Expression is too complex")
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        value = node.value
        if abs(value) > 1e12:
            raise ValueError("Number is outside the supported range")
        return value
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
        return _UNARY[type(node.op)](_evaluate(node.operand, depth + 1))
    if isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
        left = _evaluate(node.left, depth + 1)
        right = _evaluate(node.right, depth + 1)
        if isinstance(node.op, ast.Pow) and abs(right) > 100:
            raise ValueError("Exponent is outside the supported range")
        value = _BINARY[type(node.op)](left, right)
        if isinstance(value, complex) or not math.isfinite(float(value)) or abs(value) > 1e100:
            raise ValueError("Result is outside the supported range")
        return value
    raise ValueError("Only basic arithmetic is supported")


def calculate_query(text):
    """Return an arithmetic result, or None when the input is not a calculation."""
    if not isinstance(text, str):
        return None
    expression = text.strip().casefold().rstrip("?.! ")
    prefixes = (
        "what is ", "what's ", "what will be ", "what will we ",
        "what would be ", "what is the value of ", "how much is ",
        "what do we get if ", "calculate ",
        "compute ", "solve ",
    )
    for prefix in prefixes:
        if expression.startswith(prefix):
            expression = expression[len(prefix):].strip()
            break
    expression = _normalize_spoken_operators(expression)
    expression = re.sub(r"\s+", " ", expression).strip()
    if len(expression) > 100 or not re.fullmatch(r"[0-9\s()+\-*/%.^]+", expression):
        return None
    if not re.search(r"[+*/%^]|(?<!^)-", expression):
        return None
    expression = expression.replace("^", "**")
    try:
        tree = ast.parse(expression, mode="eval")
        result = _evaluate(tree.body)
    except (SyntaxError, ValueError, ZeroDivisionError, OverflowError):
        return "I could not evaluate that arithmetic expression safely."
    if isinstance(result, int) or float(result).is_integer():
        return str(int(result))
    return format(float(result), ".12g")
