"""Makes the zip file that people download: the committed files plus the built pages.

    python scripts/make-release.py 0.1.0

Only files that git tracks go in, so notes, backups and maps on this computer cannot slip in.
Writes release/value-stream-maps-<version>.zip and its SHA-256 checksum. Uploads nothing.
"""

import hashlib
import pathlib
import re
import shutil
import subprocess
import sys
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]


def main() -> None:
    version = sys.argv[1] if len(sys.argv) == 2 else ""
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise SystemExit("Give a version, such as 0.1.0")

    def git(*args: str) -> str:
        return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True, text=True,
                              encoding="utf-8").stdout

    if git("status", "--porcelain"):
        raise SystemExit("There are changes that are not committed. Commit them first.")
    npm = shutil.which("npm")
    if npm is None:
        raise SystemExit("Node.js is needed to build the pages.")
    shutil.rmtree(ROOT / "frontend/dist", ignore_errors=True)
    subprocess.run([npm, "ci", "--ignore-scripts"], cwd=ROOT / "frontend", check=True)
    subprocess.run([npm, "run", "build"], cwd=ROOT / "frontend", check=True)
    out = ROOT / "release"
    out.mkdir(exist_ok=True)
    name = f"value-stream-maps-{version}"
    files = [ROOT / f for f in git("ls-files", "-z").split("\0") if f]
    files += sorted(p for p in (ROOT / "frontend/dist").rglob("*") if p.is_file())
    # The pages contain other people's code and fonts: their licences go along.
    tree = subprocess.run([npm, "ls", "--omit=dev", "--all", "--parseable"], cwd=ROOT / "frontend",
                          check=True, capture_output=True, text=True, encoding="utf-8").stdout
    licences = {}
    for folder in map(pathlib.Path, tree.splitlines()[1:]):
        for found in sorted(folder.glob("[Ll][Ii][Cc][Ee][Nn][SsCc][Ee]*")):
            licences[folder.relative_to(ROOT / "frontend/node_modules").as_posix()] = found.read_text(encoding="utf-8")
    notices = "\n\n".join(f"===== {k} =====\n{v}" for k, v in sorted(licences.items()))
    with zipfile.ZipFile(out / f"{name}.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            info = zipfile.ZipInfo.from_file(f, f"{name}/{f.relative_to(ROOT).as_posix()}")
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (0o755 if f.suffix == ".sh" else 0o644) << 16
            z.writestr(info, f.read_bytes())
        z.writestr(f"{name}/THIRD-PARTY-LICENCES.txt", notices)
    digest = hashlib.sha256((out / f"{name}.zip").read_bytes()).hexdigest()
    (out / f"{name}.zip.sha256").write_text(f"{digest}  {name}.zip\n", encoding="ascii")
    print(f"{out / name}.zip\n{len(files)} files, SHA-256 {digest}")


if __name__ == "__main__":
    main()
