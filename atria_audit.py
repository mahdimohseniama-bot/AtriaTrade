from pathlib import Path
import ast

ROOT = Path.cwd()
TARGETS = [
    "src/adapters/wallex_paper.py",
    "src/adapters/paper_factory.py",
    "src/core/order_executor.py",
    "src/core/paper_live_runner.py",
    "tests/test_wallex_paper.py",
    "tests/test_paper_factory.py",
]

KEYWORDS = (
    "requests.",
    "http",
    "orderbook",
    "get_order_book",
    "get_orderbook",
    "create_order",
    "place_order",
    "execute_paper_order",
    "live",
    "api_key",
    "withdraw",
    "fallback",
    "market_price",
    "kill",
)

for relative_path in TARGETS:
    path = ROOT / relative_path
    print(f"\n=== {relative_path} ===")

    if not path.is_file():
        print("MISSING")
        continue

    text = path.read_text(encoding="utf-8")
    print(f"LINES={len(text.splitlines())}")

    try:
        tree = ast.parse(text)
    except SyntaxError as exc:
        print(f"SYNTAX_ERROR={exc}")
        continue

    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            print(f"CLASS={node.name}:LINE={node.lineno}")
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            print(f"FUNCTION={node.name}:LINE={node.lineno}")

    print("KEYWORD_LINES:")
    for number, line in enumerate(text.splitlines(), 1):
        if any(keyword in line.lower() for keyword in KEYWORDS):
            print(f"{number}: {line.strip()}")

print("\n=== Additional Wallex files ===")
for name in ("test_wallex_live_readonly.py", "wallex_missing_fixes.py"):
    path = ROOT / name
    print(f"{name}: {'FOUND' if path.is_file() else 'MISSING'}")
    if path.is_file():
        print(path.read_text(encoding="utf-8"))
