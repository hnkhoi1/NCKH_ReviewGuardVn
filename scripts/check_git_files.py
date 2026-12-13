"""Check the Git index for private data paths or local files before committing."""
import subprocess
from pathlib import PurePosixPath


def blocked(name: str) -> bool:
    path = PurePosixPath(name.lower())
    if path.parts[0] == "data":
        return str(path) not in {
            "data/readme.md", "data/sample/synthetic_reviews.csv",
            "data/raw/.gitkeep", "data/external/.gitkeep",
            "data/interim/.gitkeep", "data/processed/.gitkeep",
        }
    if path.name == ".env" or (path.name.startswith(".env.") and path.name != ".env.example"):
        return True
    if set(path.parts) & {"mlruns", "mlartifacts", ".venv", "venv", "__pycache__"}:
        return True
    return path.suffix in {
        ".key", ".pem", ".db", ".db-wal", ".db-shm", ".db-journal", ".sqlite", ".sqlite3",
        ".pt", ".pth", ".ckpt", ".joblib", ".pkl", ".safetensors", ".onnx",
    }


if __name__ == "__main__":
    files = subprocess.check_output(["git", "ls-files", "--full-name", "-z", "--", ":/"])
    names = [p.decode("utf-8", errors="replace") for p in files.split(b"\0") if p]
    rejected = [p for p in names if blocked(p)]
    if rejected:
        print("Check these tracked paths before pushing:")
        for name in rejected:
            print(f"  {name!r}")
        raise SystemExit(1)
    print("OK: tracked paths passed the ReviewGuard file policy.")
