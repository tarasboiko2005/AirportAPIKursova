"""Guards the layer rules from CLAUDE.md: api -> application -> domain, infrastructure on the side.

It reads the source files and looks at their imports, so a wrong import fails the tests
instead of waiting for a code review.
"""

import ast
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src" / "airport"
STDLIB = set(sys.stdlib_module_names) | {"__future__"}

# The only api modules allowed to know about infrastructure: they wire the real
# implementations to the interfaces (the "composition root"). Routers and schemas never do.
COMPOSITION_ROOT = {"dependencies.py", "main.py", "background.py"}


def imported_modules(path: Path) -> set[str]:
    """Full dotted names of everything the file imports (absolute imports only)."""
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module)
    return names


def layer_files(layer: str) -> list[Path]:
    return sorted((SRC / layer).rglob("*.py"))


def is_inside(module: str, package: str) -> bool:
    return module == package or module.startswith(package + ".")


def third_party(modules: set[str]) -> set[str]:
    return {m for m in modules if m.split(".")[0] not in STDLIB and not is_inside(m, "airport")}


def test_domain_imports_only_the_domain() -> None:
    for path in layer_files("domain"):
        for module in imported_modules(path):
            allowed = module.split(".")[0] in STDLIB or is_inside(module, "airport.domain")
            assert allowed, f"{path.relative_to(SRC)} imports {module}"


def test_application_imports_only_domain_and_itself() -> None:
    for path in layer_files("application"):
        for module in imported_modules(path):
            allowed = (
                module.split(".")[0] in STDLIB
                or is_inside(module, "airport.domain")
                or is_inside(module, "airport.application")
            )
            assert allowed, f"{path.relative_to(SRC)} imports {module}"


def test_infrastructure_does_not_import_the_api() -> None:
    for path in layer_files("infrastructure"):
        for module in imported_modules(path):
            assert not is_inside(module, "airport.api"), f"{path.relative_to(SRC)} imports {module}"


def test_only_the_composition_root_touches_infrastructure_in_the_api() -> None:
    for path in layer_files("api"):
        if path.name in COMPOSITION_ROOT:
            continue
        for module in imported_modules(path):
            assert not is_inside(module, "airport.infrastructure"), (
                f"{path.relative_to(SRC)} imports {module}"
            )
            assert module.split(".")[0] not in {"sqlalchemy", "redis", "httpx"}, (
                f"{path.relative_to(SRC)} imports {module}"
            )


def test_the_checks_see_something() -> None:
    # Guards against a silently empty check (e.g. a wrong path would make every loop pass).
    assert len(layer_files("domain")) > 5
    assert any(
        m.startswith("sqlalchemy")
        for m in third_party(imported_modules(SRC / "api" / "dependencies.py"))
    )
