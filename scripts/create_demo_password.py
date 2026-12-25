"""Create a persistent password for the local demo database."""

from pathlib import Path
from secrets import token_urlsafe
from sys import argv
from tempfile import NamedTemporaryFile


def create_demo_password(path: Path) -> None:
    """Create the password file once, including when two setups run together."""
    if path.is_file():
        return

    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as generated:
        temporary = Path(generated.name)
        generated.write(token_urlsafe(32).encode("ascii"))

    try:
        path.hardlink_to(temporary)
    except FileExistsError:
        return
    finally:
        temporary.unlink()


if __name__ == "__main__":
    create_demo_password(Path(argv[1]))
