"""Фронтенд: app → features → shared, shared/ui не ходит в API.

Спецификаторы ищутся по всему тексту файла без комментариев, поэтому
многострочный `import {\n a,\n} from "..."`, `export … from`, `import()` и
`require()` проверяются так же, как однострочный импорт.
"""

import re
from pathlib import Path

from common import ROOT, finish, spec

SPECIFIER = re.compile(
    r"""(?:\bfrom\s*|\bimport\s*\(\s*|\bimport\s+|\brequire\s*\(\s*)(['"])([^'"\n]+)\1"""
)
# Строки идут первыми: `//` внутри "https://..." не начинает комментарий.
TOKEN = re.compile(r"""(['"])(?:\\.|(?!\1)[^\\\n])*\1|`(?:\\.|[^\\`])*`|//[^\n]*|/\*.*?\*/""", re.S)


def strip_comments(text: str) -> str:
    # Комментарии заменяются пробелами той же длины: номера строк сохраняются; строки не трогаем.
    def blank(m: re.Match[str]) -> str:
        t = m.group(0)
        return t if t[0] in "'\"`" else re.sub(r"[^\n]", " ", t)

    return TOKEN.sub(blank, text)


def specifiers(text: str) -> list[tuple[int, str]]:
    clean = strip_comments(text)
    return [(clean.count("\n", 0, m.start()) + 1, m.group(2)) for m in SPECIFIER.finditer(clean)]


def target(spec_: str, rel: str, src: Path) -> str | None:
    """Путь цели относительно frontend/src (или app/… для frontend/app)."""
    if spec_.startswith("@/"):
        return spec_[2:]
    if spec_.startswith("."):
        path = (src / rel).parent.joinpath(spec_).resolve()
        try:
            return str(path.relative_to(src.resolve()))
        except ValueError:
            try:
                return "app/" + str(path.relative_to((src.parent / "app").resolve()))
            except ValueError:
                return None
    return None


def violations(rel: str, text: str, rules: dict[str, list[str]], src: Path) -> list[str]:
    problems: list[str] = []
    for line_no, spec_ in specifiers(text):
        t = target(spec_, rel, src)
        if t is None:
            continue
        for owner, banned in rules.items():
            if rel.startswith(owner + "/"):
                for b in banned:
                    if t == b or t.startswith(b + "/"):
                        problems.append(f"frontend/src/{rel}:{line_no} {owner} импортирует {b}")
    return problems


def check(root: Path, rules: dict[str, list[str]]) -> list[str]:
    src = root / "frontend" / "src"
    problems: list[str] = []
    for f in sorted(src.rglob("*")) if src.is_dir() else []:
        if f.suffix not in {".ts", ".tsx"} or "node_modules" in f.parts:
            continue
        problems += violations(str(f.relative_to(src)), f.read_text(encoding="utf-8"), rules, src)
    return problems


if __name__ == "__main__":
    finish(check(ROOT, spec()["imports"]["frontend"]))
