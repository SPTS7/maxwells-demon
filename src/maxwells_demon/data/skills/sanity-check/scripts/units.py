"""Unit and limit checks for a formula.

check_dimension("m*a", {"m": "kg", "a": "m/s**2"}, "N") -> True
check_limit("sin(x)/x", "x", "0", "1") -> True

Command line: a JSON object on stdin, a JSON result on stdout.
  {"check": "dimension", "expr": "m*a", "units": {"m": "kg", "a": "m/s**2"}, "expected": "N"}
  {"check": "limit", "expr": "sin(x)/x", "symbol": "x", "to": "0", "expected": "1"}
Prints {"ok": true|false, ...}, or {"error": "..."} with exit status 1.
Needs pint and sympy. Write powers as ** (not ^).
"""
import ast
import json
import sys

_BINOPS = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow)
_UNARY = (ast.USub, ast.UAdd)

_REGISTRY = None


def _ureg():
    global _REGISTRY
    if _REGISTRY is None:
        import pint

        _REGISTRY = pint.UnitRegistry()
    return _REGISTRY


def _quantity(spec: str):
    ureg = _ureg()
    q = ureg(spec) if spec.strip() else ureg.Quantity(1)
    return q if isinstance(q, ureg.Quantity) else ureg.Quantity(q)


def _is_number(node: ast.AST) -> bool:
    return (isinstance(node, ast.Constant) and type(node.value) in (int, float))


def _eval(node: ast.AST, env: dict):
    """Evaluate a parsed expression: names, numbers, + - * / **, unary minus. Nothing else."""
    if isinstance(node, ast.Expression):
        return _eval(node.body, env)
    if _is_number(node):
        return _ureg().Quantity(node.value)
    if isinstance(node, ast.Name):
        if node.id not in env:
            raise ValueError(f"unknown name {node.id!r}: give its unit")
        return env[node.id]
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, _UNARY):
        v = _eval(node.operand, env)
        return -v if isinstance(node.op, ast.USub) else v
    if isinstance(node, ast.BinOp) and isinstance(node.op, _BINOPS):
        left, right = _eval(node.left, env), _eval(node.right, env)
        if isinstance(node.op, (ast.Add, ast.Sub)):
            if left.dimensionality != right.dimensionality:
                raise ValueError(
                    f"cannot add {left.dimensionality} and {right.dimensionality} "
                    f"in {ast.unparse(node)!r}"
                )
            return left + right if isinstance(node.op, ast.Add) else left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            return left / right
        if not right.dimensionless:
            raise ValueError(f"exponent has dimension {right.dimensionality} in {ast.unparse(node)!r}")
        return left ** right.to("dimensionless").magnitude
    raise ValueError(f"not allowed in a unit check: {type(node).__name__}")


def check_dimension(expr: str, units: dict[str, str], expected: str) -> bool:
    """Whether `expr`, with each name carrying its unit from `units`, has the dimension of `expected`."""
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as e:
        raise ValueError(f"cannot parse {expr!r}: {e.msg}") from e
    # Validate the whole tree before evaluating any of it.
    for node in ast.walk(tree):
        ok = (isinstance(node, (ast.Expression, ast.Name, ast.BinOp, ast.UnaryOp, ast.Load))
              or isinstance(node, _BINOPS + _UNARY) or _is_number(node))
        if not ok:
            raise ValueError(f"not allowed in a unit check: {type(node).__name__}")
    env = {name: _quantity(spec) for name, spec in units.items()}
    result = _eval(tree, env)
    return result.dimensionality == _quantity(expected).dimensionality


# Functions a limit expression may call; every other call is rejected before sympy sees it.
_FUNCS = frozenset(
    "sin cos tan cot sec csc asin acos atan atan2 sinh cosh tanh asinh acosh atanh "
    "exp log sqrt Abs sign floor ceiling factorial gamma erf erfc besselj bessely Rational".split()
)


def _check_sympy_text(text: str) -> None:
    """sympy parses with eval, so allow only arithmetic, plain names and calls to _FUNCS."""
    try:
        tree = ast.parse(text, mode="eval")
    except SyntaxError as e:
        raise ValueError(f"cannot parse {text!r}: {e.msg}") from e
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            if not (isinstance(node.func, ast.Name) and node.func.id in _FUNCS) or node.keywords:
                raise ValueError(f"call not allowed in {text!r}: {ast.unparse(node.func)}")
        elif isinstance(node, ast.Name):
            if node.id.startswith("_"):
                raise ValueError(f"name not allowed in {text!r}: {node.id}")
        elif not (isinstance(node, (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Load))
                  or isinstance(node, _BINOPS + _UNARY) or _is_number(node)):
            raise ValueError(f"not allowed in {text!r}: {type(node).__name__}")


def _sympify(text: str):
    import sympy

    _check_sympy_text(text)
    return sympy.sympify(text, convert_xor=False)


def check_limit(expr: str, symbol: str, to: str, expected: str, direction: str = "+") -> bool:
    """Whether expr -> expected as symbol -> to (`oo` is infinity; direction '+', '-' or '+-')."""
    import sympy

    if not symbol.isidentifier() or symbol.startswith("_"):
        raise ValueError(f"bad symbol name {symbol!r}")
    got = sympy.limit(_sympify(expr), sympy.Symbol(symbol), _sympify(to), dir=direction)
    want = _sympify(expected)
    if got == want:
        return True
    diff = sympy.simplify(got - want)
    return bool(diff == 0)


def _main() -> int:
    try:
        req = json.load(sys.stdin)
        check = req.get("check", "dimension")
        if check == "dimension":
            ok = check_dimension(req["expr"], req.get("units", {}), req["expected"])
            out = {"ok": ok, "expr": req["expr"], "expected": req["expected"]}
        elif check == "limit":
            ok = check_limit(req["expr"], req["symbol"], req["to"], req["expected"],
                             req.get("direction", "+"))
            out = {"ok": ok, "expr": req["expr"], "to": req["to"], "expected": req["expected"]}
        else:
            raise ValueError(f"unknown check {check!r}: use 'dimension' or 'limit'")
    except (ValueError, KeyError, TypeError, json.JSONDecodeError) as e:
        print(json.dumps({"error": f"{type(e).__name__}: {e}"}))
        return 1
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(_main())
