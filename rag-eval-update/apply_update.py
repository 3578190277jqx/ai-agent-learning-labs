"""Install the evaluation corpus in the user's existing KB project."""
import argparse
import filecmp
import shutil
import tempfile
from pathlib import Path

DEFAULT_TARGET = Path(r"E:\ai-agent study\files")
BUNDLE = Path(__file__).resolve().parent


def install(target: Path) -> Path | None:
    target = target.resolve()
    docs = target / "docs"
    eval_path = target / "eval_set.json"
    if not all((target / name).is_file() for name in ("kb.py", "evaluate.py")):
        raise SystemExit(f"Project files not found: {target}")
    if not docs.is_dir() or not eval_path.is_file():
        raise SystemExit(f"Expected docs and eval_set.json in: {target}")

    new_docs = sorted((BUNDLE / "docs").glob("*.md"))
    new_eval = BUNDLE / "eval_set.json"
    if len(new_docs) != 3 or not new_eval.is_file():
        raise SystemExit("Extract the entire ZIP, including the docs folder.")

    missing_docs = []
    for source in new_docs:
        destination = docs / source.name
        if not destination.exists():
            missing_docs.append(source)
        elif not filecmp.cmp(source, destination, shallow=False):
            raise SystemExit(f"Conflicting document, no changes applied: {destination}")

    old_test = docs / "test.txt"
    replace_eval = not filecmp.cmp(new_eval, eval_path, shallow=False)
    if not (missing_docs or replace_eval or old_test.is_file()):
        return None

    backup = Path(tempfile.mkdtemp(prefix="rag-eval-backup-", dir=target))
    if replace_eval:
        staged_eval = backup / "new-eval.tmp"
        shutil.copyfile(eval_path, backup / eval_path.name)
        shutil.copyfile(new_eval, staged_eval)

    caches = [target / "kb_cache.json", *target.glob("kb_cache_[0-9]*_[0-9]*.json")]
    for old_file in [old_test, *caches]:
        if old_file.is_file():
            shutil.move(old_file, backup / old_file.name)

    for source in missing_docs:
        shutil.copyfile(source, docs / source.name)
    if replace_eval:
        staged_eval.replace(eval_path)
    return backup


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", nargs="?", type=Path, default=DEFAULT_TARGET)
    backup = install(parser.parse_args().target)
    if backup:
        print(f"Updated documents and evaluation set. Previous files: {backup}")
    else:
        print("The evaluation update is already installed.")

