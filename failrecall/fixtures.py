"""Generate tiny failing programs inside disposable directories."""
from dataclasses import dataclass
import sys

from .scoring import Evidence


@dataclass(frozen=True)
class Case:
    name: str
    file: str
    source: str
    command: tuple[str, ...]
    expected: Evidence


# All markers are deterministic. No fixture needs a service or package download.
SCENARIOS = {
    "multiple": [
        ("subtotal", "expected 4200 cents"),
        ("rounding", "round half to even"),
        ("currency", "expected CAD"),
        ("discount", "coupon expired"),
    ],
    "noisy": [("manifest", "unknown manifest version")],
    "stderr": [("upload", "upload rejected")],
    "multiline": [("profile", "invalid postal code")],
}
RUNNERS = ("pytest", "go", "node")
EXTRA = {
    "stderr": "storage quota exceeded",
    "multiline": "field billing.address.postcode",
}


def make_case(runner: str, kind: str) -> Case:
    name = f"{runner}/{kind}"
    tests, diagnostics, parts = [], [], []
    for label, message in SCENARIOS[kind]:
        diagnostics.append(message)
        if kind in EXTRA:
            diagnostics.append(EXTRA[kind])
        detail = message + ("\\n" + EXTRA[kind] if kind == "multiline" else "")
        if runner == "pytest":
            identifier = "test_" + label
            lines = [f"def {identifier}():"]
            if kind == "stderr":
                lines.append(f'    print("{EXTRA[kind]}", file=sys.stderr)')
            if kind == "noisy":
                lines.append('    print("\\n".join(f"read record {i}" for i in range(100)))')
            lines.append(f'    raise AssertionError("{detail}")')
            parts.append("\n".join(lines))
        elif runner == "go":
            identifier = "Test" + label.capitalize()
            lines = [f"func {identifier}(t *testing.T) {{"]
            if kind == "stderr":
                lines.append(f'    fmt.Fprintln(os.Stderr, "{EXTRA[kind]}")')
            if kind == "noisy":
                lines.append('    for i:=0;i<100;i++ { fmt.Println("read record", i) }')
            lines.extend([f'    t.Fatal("{detail}")', "}"])
            parts.append("\n".join(lines))
        elif runner == "node":
            identifier = "check_" + label
            lines = [f'test("{identifier}", () => {{']
            if kind == "stderr":
                lines.append(f'  console.error("{EXTRA[kind]}");')
            if kind == "noisy":
                lines.append('  for (let i=0;i<100;i++) console.log("read record", i);')
            lines.extend([f'  throw new Error("{detail}");', "});"])
            parts.append("\n".join(lines))
        else:
            raise ValueError(f"unknown runner {runner}")
        tests.append(identifier)

    body = "\n\n".join(parts) + "\n"
    if runner == "pytest":
        file = "test_cart.py"
        source = "import sys\n\n" + body
        command = (sys.executable, "-m", "pytest", "-q", "--color=no", "--tb=short", file)
    elif runner == "go":
        file = "cart_test.go"
        imports = {"stderr": 'import ("fmt"; "os")', "noisy": 'import "fmt"'}
        source = 'package cart\nimport "testing"\n' + imports.get(kind, "") + "\n" + body
        command = ("go", "test", "-count=1", "-v", ".")
    else:
        file = "cart.test.cjs"
        source = 'const test = require("node:test");\n' + body
        command = ("node", "--test", "--test-reporter=tap", file)
    return Case(name, file, source, command, Evidence(tuple(tests), tuple(diagnostics)))
