"""Generate failing suites for installed Cargo, Maven, Jest and Vitest."""
import argparse
from pathlib import Path
import tempfile

from failrecall.bench import execute
from failrecall.compress import compress


def fixture(name, root, modules):
    if name == "cargo":
        (root / "Cargo.toml").write_text('[package]\nname="audit"\nversion="0.1.0"\nedition="2021"\n')
        (root / "src").mkdir()
        (root / "src/lib.rs").write_text(
            ''.join(f"#[test] fn passes_{i}() {{}}\n" for i in range(12)) +
            '#[test] fn shelf_snapshot() { panic!("catalog entry stale"); }\n')
        return ("cargo", "test", "--offline")
    if name == "maven":
        (root / "pom.xml").write_text("""<project>
<modelVersion>4.0.0</modelVersion><groupId>audit</groupId>
<artifactId>demo</artifactId><version>1</version>
<properties><maven.compiler.source>17</maven.compiler.source>
<maven.compiler.target>17</maven.compiler.target></properties>
<dependencies><dependency><groupId>junit</groupId><artifactId>junit</artifactId>
<version>4.13.2</version><scope>test</scope></dependency></dependencies></project>""")
        src = root / "src/test/java"
        src.mkdir(parents=True)
        (src / "StockTest.java").write_text("""public class StockTest {
  @org.junit.Test public void shelf_snapshot() { org.junit.Assert.fail("catalog entry stale"); }
}""")
        return ("mvn", "-B", "-ntp", "test")
    (root / "package.json").write_text('{"private":true}')
    (root / "stock.test.js").write_text(
        ''.join(f"test('passes {i}', () => {{}})\n" for i in range(12)) +
        "test('shelf_snapshot', () => { throw Error('catalog entry stale') })\n")
    if name == "jest":
        return ("node", str(modules / "jest/bin/jest.js"), "--runInBand", "--verbose")
    return ("node", str(modules / "vitest/vitest.mjs"), "run", "--globals", "--reporter=verbose")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runner", nargs="+", choices=("cargo", "maven", "jest", "vitest"))
    parser.add_argument("--modules", type=Path, default=Path("node_modules"))
    args = parser.parse_args()
    for name in args.runner:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            raw, status = execute(fixture(name, root, args.modules.resolve()), root)
            out = compress(raw)
            if (not status or len(out) >= len(raw)
                    or any(m not in out for m in (b"shelf_snapshot", b"catalog entry stale"))):
                raise RuntimeError(f"{name}: {status} {raw[-1800:]!r}")
            print(f"{name}: exit {status}, {len(raw)} -> {len(out)} bytes, evidence present")


if __name__ == "__main__":
    main()
