"""Reproducible source-only Lambda archive. Uses runtime-provided boto3."""
import hashlib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT = ROOT / "dist" / "retailx-lambda.zip"


def build(target=ARTIFACT):
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w") as archive:
        for path in ("cloud/__init__.py","cloud/contract.py","cloud/handler.py"):
            info = zipfile.ZipInfo(path, date_time=(2020,1,1,0,0,0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, (ROOT/path).read_text(encoding="utf8").encode())
    return hashlib.sha256(target.read_bytes()).hexdigest()


if __name__ == "__main__":
    print(ARTIFACT.name, "SHA256", build())
