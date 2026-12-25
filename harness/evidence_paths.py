"""Read-only, repository-confined static evidence reference validation.

Python references must identify an AST declaration, not a comment, string, or
method of an unrelated class. Non-Python implementation files are path-validated
only: a language-specific symbol validator is a separate requirement.
"""
import ast
import os
from pathlib import Path


def confined_file(root, rel):
    if (not isinstance(rel, str) or not rel or os.path.isabs(rel)
            or "\\" in rel or ":" in rel or "\0" in rel or ".." in rel.split("/")):
        return None
    base = os.path.realpath(root)
    path = os.path.realpath(os.path.join(base, rel))
    if os.path.commonpath((base, path)) != base or path == base or not os.path.isfile(path):
        return None
    return path


def _python_declarations(path, tests_only=False):
    try:
        tree = ast.parse(Path(path).read_bytes(), filename=path)
    except (OSError, SyntaxError, ValueError):
        return set()
    result = set()

    def visit(nodes, prefix=()):
        for node in nodes:
            if isinstance(node, ast.ClassDef):
                if not tests_only:
                    result.update((node.name, ".".join((*prefix, node.name))))
                visit(node.body, (*prefix, node.name))
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if not tests_only or node.name.startswith("test_"):
                    result.update((node.name, ".".join((*prefix, node.name))))
                # Do not treat local nested helpers as discoverable test methods.
                if not tests_only:
                    visit(node.body, (*prefix, node.name))

    visit(tree.body)
    return result


def implementation_reference_valid(root, reference):
    if not isinstance(reference, str):
        return False
    rel, sep, symbol = reference.partition(":")
    path = confined_file(root, rel)
    if not path or (sep and not symbol):
        return False
    if sep and rel.endswith(".py"):
        return symbol in _python_declarations(path)
    return True


def test_reference_valid(root, rel, name):
    path = confined_file(root, rel)
    return bool(path and rel.endswith(".py") and isinstance(name, str)
                and name in _python_declarations(path, tests_only=True))


# This is a helper imported by tests, not a pytest test itself.
test_reference_valid.__test__ = False
