"""Unit and limit checks for a formula.

check_dimension("m*a", {"m": "kg", "a": "m/s**2"}, "N") -> True
check_limit("sin(x)/x", "x", "0", "1") -> True

Command line: a JSON object on stdin, a JSON result on stdout.
  {"check": "dimension", "expr": "m*a", "units": {"m": "kg", "a": "m/s**2"}, "expected": "N"}
  {"check": "limit", "expr": "sin(x)/x", "symbol": "x", "to": "0", "expected": "1"}
Prints {"ok": true|false, ...}, or {"error": "..."} with exit status 1.
Needs pint and sympy. Write powers as ** (not ^). In limits every name is a plain symbol
(N, E, S, beta, gamma ... included) except `oo` (infinity) and `pi`; Euler's number is exp(1).
Guards against accidental blow-up: integer literals at most 1e6 in size, constant
exponents at most 100 in size.
"""
import ast
import json
import math
import sys

MAX_INT = 10**6
MAX_EXPONENT = 100

_BINOPS = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow)
_UNARY = (ast.USub, ast.UAdd)
_STRUCTURE = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Load, ast.Name) + _BINOPS + _UNARY

# Functions a limit expression may call; every other call is rejected before sympy sees it.
_FUNCS = frozenset(
    "sin cos tan cot sec csc asin acos atan atan2 sinh cosh tanh asinh acosh atanh "
    "exp log sqrt Abs sign floor ceiling factorial gamma erf erfc besselj bessely Rational".split()
)
_CONSTANTS = frozenset({"oo", "pi"})

_REGISTRY = None


def _ureg():
    global _REGISTRY
    if _REGISTRY is None:
        import pint

        _REGISTRY = pint.UnitRegistry()
    return _REGISTRY


def _number(node: ast.AST, text: str) -> bool:
    """Whether node is a numeric literal; raise if it is one that is out of bounds."""
    if not (isinstance(node, ast.Constant) and type(node.value) in (int, float)):
        return False
    if not math.isfinite(node.value):
        raise ValueError(f"non-finite number in {text!r}")
    if type(node.value) is int and abs(node.value) > MAX_INT:
        raise ValueError(f"integer {node.value} in {text!r} exceeds {MAX_INT}")
    return True


def _const(node: ast.AST) -> float:
    """Float value of a name-free arithmetic subtree (overflow -> ValueError)."""
    try:
        if isinstance(node, ast.Constant):
            return float(node.value)
        if isinstance(node, ast.UnaryOp):
            v = _const(node.operand)
            return -v if isinstance(node.op, ast.USub) else v
        a, b = _const(node.left), _const(node.right)
        op = node.op
        v = (a + b if isinstance(op, ast.Add) else a - b if isinstance(op, ast.Sub)
             else a * b if isinstance(op, ast.Mult) else a / b if isinstance(op, ast.Div)
             else a ** b)
    except (OverflowError, ZeroDivisionError) as e:
        raise ValueError(f"constant {ast.unparse(node)!r}: {e}") from e
    if isinstance(v, complex) or not math.isfinite(v):
        raise ValueError(f"constant {ast.unparse(node)!r} is not a finite real number")
    return v


def _validate(text: str, funcs: frozenset = frozenset()) -> tuple[ast.Expression, set[str], set[str]]:
    """Parse and check the whole tree before anything is evaluated.

    Returns the tree, the plain names and the names of the functions called.
    """
    if not isinstance(text, str):
        raise ValueError(f"expected an expression string, got {type(text).__name__}")
    try:
        tree = ast.parse(text, mode="eval")
    except SyntaxError as e:
        raise ValueError(f"cannot parse {text!r}: {e.msg}") from e
    names: set[str] = set()
    called: set[int] = set()
    used: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            if not (isinstance(node.func, ast.Name) and node.func.id in funcs) or node.keywords:
                raise ValueError(f"call not allowed in {text!r}: {ast.unparse(node.func)}")
            called.add(id(node.func))
            used.add(node.func.id)
        elif isinstance(node, ast.Name):
            if node.id.startswith("_"):
                raise ValueError(f"name not allowed in {text!r}: {node.id}")
            if id(node) not in called:
                names.add(node.id)
        elif not (_number(node, text) or isinstance(node, _STRUCTURE)):
            raise ValueError(f"not allowed in {text!r}: {type(node).__name__}")
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow):
            exponent = node.right
            if not any(isinstance(n, (ast.Name, ast.Call)) for n in ast.walk(exponent)):
                if abs(_const(exponent)) > MAX_EXPONENT:
                    raise ValueError(f"exponent {ast.unparse(exponent)!r} exceeds {MAX_EXPONENT}")
    return tree, names, used


def _quantity(spec: str):
    ureg = _ureg()
    q = ureg(spec) if spec.strip() else ureg.Quantity(1)
    return q if isinstance(q, ureg.Quantity) else ureg.Quantity(q)


def _eval(node: ast.AST, env: dict):
    """Evaluate a validated tree over Pint quantities (numbers as floats)."""
    if isinstance(node, ast.Expression):
        return _eval(node.body, env)
    if isinstance(node, ast.Constant):
        return _ureg().Quantity(float(node.value))
    if isinstance(node, ast.Name):
        if node.id not in env:
            raise ValueError(f"unknown name {node.id!r}: give its unit")
        return env[node.id]
    if isinstance(node, ast.UnaryOp):
        v = _eval(node.operand, env)
        return -v if isinstance(node.op, ast.USub) else v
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
    p = right.to("dimensionless").magnitude
    if abs(p) > MAX_EXPONENT:
        raise ValueError(f"exponent {p} exceeds {MAX_EXPONENT} in {ast.unparse(node)!r}")
    return left**p


def check_dimension(expr: str, units: dict[str, str], expected: str) -> bool:
    """Whether `expr`, with each name carrying its unit from `units`, has the dimension of `expected`."""
    import pint

    tree, _, _ = _validate(expr)
    try:
        env = {name: _quantity(spec) for name, spec in units.items()}
        result = _eval(tree, env)
        return bool(result.dimensionality == _quantity(expected).dimensionality)
    except ValueError:
        raise
    except (pint.errors.PintError, AttributeError, AssertionError, TypeError,
            OverflowError, ZeroDivisionError) as e:
        raise ValueError(f"unit error: {type(e).__name__}: {e}") from e


def check_limit(expr: str, symbol: str, to: str, expected: str, direction: str = "+") -> bool:
    """Whether expr -> expected as symbol -> to (`oo` is infinity; direction '+', '-' or '+-')."""
    import sympy

    if not isinstance(symbol, str) or not symbol.isidentifier() or symbol.startswith("_"):
        raise ValueError(f"bad symbol name {symbol!r}")
    parsed = {}
    names, funcs = {symbol}, set()
    for key, text in (("expr", expr), ("to", to), ("expected", expected)):
        parsed[key], found, called = _validate(text, _FUNCS)
        names |= found
        funcs |= called
    if names & funcs:
        raise ValueError(f"used both as a variable and a function: {', '.join(sorted(names & funcs))}")
    # Every plain name is a Symbol, so N, E, S, Q, beta, gamma ... are not sympy objects.
    local = {n: sympy.Symbol(n) for n in names - _CONSTANTS}
    local[symbol] = sympy.Symbol(symbol)
    try:
        f, at, want = (sympy.sympify(ast.unparse(parsed[k]), locals=local, convert_xor=False)
                       for k in ("expr", "to", "expected"))
        got = sympy.limit(f, local[symbol], at, dir=direction)
        if got == want:
            return True
        return bool(sympy.simplify(got - want) == 0)
    except (sympy.SympifyError, TypeError, AttributeError, NotImplementedError) as e:
        raise ValueError(f"limit failed: {type(e).__name__}: {e}") from e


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
    except (ValueError, KeyError, TypeError, AttributeError, json.JSONDecodeError) as e:
        print(json.dumps({"error": f"{type(e).__name__}: {e}"}))
        return 1
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(_main())
