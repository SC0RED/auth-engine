#!/usr/bin/env python3
"""Abbreviation Checker - Essential List Only.

Checks for the most problematic abbreviations that hurt code readability.
Focuses on the 80/20 rule: catch the worst offenders, not every possible case.

Supports escape hatch: # noqa: ABBREV001
"""

import ast
import sys
from pathlib import Path


class AbbreviationChecker(ast.NodeVisitor):
    """Check for forbidden abbreviations in code."""

    # Essential forbidden abbreviations (the worst offenders)
    FORBIDDEN = {
        # Confusing short forms
        "usr": "user",
        "pwd": "password",
        "passwd": "password",
        "auth": "authentication",
        "authn": "authentication",
        "authz": "authorization",
        # Common bad abbreviations
        "msg": "message",
        "req": "request",
        "res": "response",
        "resp": "response",
        "ctx": "context",
        "cfg": "config",
        "conf": "config",
        "db": "database",
        "conn": "connection",
        "mgr": "manager",
        "proc": "process",
        "val": "value",
        "num": "number",
        "addr": "address",
        "str": "string",  # except as type
        "obj": "object",
        "impl": "implementation",
        "spec": "specification",
        "arg": "argument",
        "param": "parameter",
        "env": "environment",
        "temp": "temporary",
        "tmp": "temporary",
        "curr": "current",
        "prev": "previous",
        "cnt": "count",
        "idx": "index",
        "len": "length",  # except len() function
        "calc": "calculate",
        "util": "utility",
    }

    def __init__(self) -> None:
        """Initialize the abbreviation checker."""
        self.violations: list[str] = []
        self.current_file = ""
        self.file_lines: list[str] = []

    def set_file_context(self, filepath: str, content: str) -> None:
        """Set current file and content for noqa checking."""
        self.current_file = filepath
        self.file_lines = content.split("\n")

    def has_noqa(self, lineno: int) -> bool:
        """Check if line has noqa comment."""
        if 0 <= lineno - 1 < len(self.file_lines):
            line = self.file_lines[lineno - 1]
            return "# noqa: ABBREV" in line or "# noqa" in line
        return False

    def check_name(self, name: str, lineno: int, context: str) -> None:
        """Check if name contains forbidden abbreviations."""
        # Skip special names
        if name in ("self", "cls", "args", "kwargs"):
            return

        # Skip if noqa comment
        if self.has_noqa(lineno):
            return

        # Allow SCREAMING_SNAKE_CASE constants — these are API contract
        # values (error codes, config keys) whose names match external specs
        if name.isupper():
            return

        # Allow common Python built-ins when used appropriately
        if name in ("str", "len") and context == "function_call":
            return

        name_lower = name.lower()

        # Check each part of snake_case names
        parts = name_lower.split("_")
        for part in parts:
            if part in self.FORBIDDEN:
                suggestion = self.FORBIDDEN[part]
                self.violations.append(
                    f"{self.current_file}:{lineno}: {context} '{name}' "
                    f"contains '{part}' - use '{suggestion}' instead"
                )
                break  # Only report first abbreviation found

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        """Check function names and parameters."""
        # Skip magic methods (__str__, __repr__, etc.)
        if node.name.startswith("__") and node.name.endswith("__"):
            self.generic_visit(node)
            return

        self.check_name(node.name, node.lineno, "Function")

        # Check parameters
        for arg in node.args.args:
            self.check_name(arg.arg, node.lineno, "Parameter")

        self.generic_visit(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        """Check async function names."""
        self.visit_FunctionDef(node)  # type: ignore

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        """Check class names."""
        self.check_name(node.name, node.lineno, "Class")
        self.generic_visit(node)

    def visit_Assign(self, node: ast.Assign) -> None:
        """Check variable names."""
        for target in node.targets:
            if isinstance(target, ast.Name):
                self.check_name(target.id, node.lineno, "Variable")
        self.generic_visit(node)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        """Check annotated variable names."""
        if isinstance(node.target, ast.Name):
            self.check_name(node.target.id, node.lineno, "Variable")
        self.generic_visit(node)


def check_file(filepath: Path) -> list[str]:
    """Check a single file for abbreviation violations."""
    try:
        with open(filepath, encoding="utf-8") as f:
            content = f.read()

        tree = ast.parse(content, filename=str(filepath))
        checker = AbbreviationChecker()
        checker.set_file_context(str(filepath), content)
        checker.visit(tree)

        return checker.violations

    except SyntaxError as e:
        return [f"{filepath}:{e.lineno}: Syntax error: {e.msg}"]
    except OSError as e:
        return [f"{filepath}: Error reading file: {e}"]


def main() -> int:
    """Main entry point."""
    if len(sys.argv) > 1:
        # Check specified files
        all_violations: list[str] = []
        for filepath in sys.argv[1:]:
            if filepath.endswith(".py"):
                violations = check_file(Path(filepath))
                all_violations.extend(violations)
    else:
        # Default: check src/ and infra/ (skip tests)
        directories = [Path("src"), Path("infra")]

        all_violations: list[str] = []

        for directory in directories:
            if directory.exists():
                for filepath in directory.rglob("*.py"):
                    if "cdk.out" in filepath.parts:
                        continue
                    violations = check_file(filepath)
                    all_violations.extend(violations)

    if all_violations:
        print("❌ Forbidden abbreviations found:\n")
        for violation in sorted(all_violations):
            print(f"  {violation}")
        print(f"\n❌ Total violations: {len(all_violations)}")
        print("\n💡 Tip: Use '# noqa: ABBREV001' to skip specific cases")
        return 1

    print("✅ No forbidden abbreviations found!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
