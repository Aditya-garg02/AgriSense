"""Run the built AgriSense dashboard and API on one local port."""

import argparse
import shutil
import subprocess

from ml.paths import BUNDLE, ROOT


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", default=8000, type=int)
    parser.add_argument("--rebuild", action="store_true", help="rebuild the frontend before serving")
    args = parser.parse_args()
    if not BUNDLE.is_file():
        parser.error("The model bundle is missing. Run python train.py --download --prefetch first.")
    frontend = ROOT / "frontend"
    if args.rebuild or not (frontend / "dist" / "index.html").is_file():
        npm = shutil.which("npm.cmd") or shutil.which("npm")
        if not npm:
            parser.error("Install Node.js to build the frontend, or provide frontend/dist.")
        if not (frontend / "node_modules" / ".bin" / "vite").exists() and not (
            frontend / "node_modules" / ".bin" / "vite.cmd"
        ).exists():
            subprocess.run([npm, "ci"], cwd=frontend, check=True)
        subprocess.run([npm, "run", "build"], cwd=frontend, check=True)

    import uvicorn

    uvicorn.run("backend.main:app", host=args.host, port=args.port)


if __name__ == "__main__":
    main()
