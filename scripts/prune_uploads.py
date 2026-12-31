"""Find unreferenced originals left by interrupted uploads after a one-day grace period."""

from argparse import ArgumentParser
from pathlib import Path
from time import time
from uuid import UUID

from sqlalchemy import select

from app.core.config import Settings
from app.db.session import Database
from app.models import Document
from app.services.storage import EXTENSIONS

GRACE_SECONDS = 24 * 60 * 60
UPLOAD_EXTENSIONS = frozenset((*EXTENSIONS.values(), ".part"))


def candidates(root: Path) -> list[str]:
    if not root.is_dir():
        return []
    cutoff = time() - GRACE_SECONDS
    results = []
    for tenant in root.iterdir():
        if tenant.is_symlink() or not tenant.is_dir() or not uuid_name(tenant.name):
            continue
        for file in tenant.iterdir():
            if file.is_symlink() or not file.is_file() or file.suffix not in UPLOAD_EXTENSIONS:
                continue
            if uuid_name(file.stem) and file.stat().st_mtime < cutoff:
                results.append(file.relative_to(root).as_posix())
    return results


def uuid_name(value: str) -> bool:
    try:
        return value == str(UUID(value))
    except ValueError:
        return False


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="remove the unreferenced files")
    args = parser.parse_args()
    settings = Settings()
    root = settings.storage_root.resolve()
    old = candidates(root)
    database = Database(settings.database_url.get_secret_value())
    try:
        with database.system() as session:
            known = set(session.scalars(select(Document.storage_path)))
        orphans = [key for key in old if key not in known]
        if args.apply:
            for key in orphans:
                path = root / key
                if path.resolve().is_relative_to(root):
                    path.unlink(missing_ok=True)
        print(f"{'Removed' if args.apply else 'Found'} {len(orphans)} unreferenced upload files.")
    finally:
        database.engine.dispose()


if __name__ == "__main__":
    main()
