"""Run the built AgriSense dashboard and API on one local port."""

import argparse
import errno
import shutil
import socket
import subprocess

from ml.paths import BUNDLE, ROOT


def serve(host, port):
    import uvicorn

    if port is not None:
        uvicorn.run("backend.main:app", host=host, port=port)
        return

    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    with socket.socket(family, socket.SOCK_STREAM) as listener:
        try:
            listener.bind((host, 8000))
        except OSError as error:
            if error.errno != errno.EADDRINUSE and getattr(error, "winerror", None) != 10048:
                raise
            listener.bind((host, 0))
            print("Port 8000 is in use. AgriSense selected a free port.", flush=True)

        port = listener.getsockname()[1]
        browser_host = {"0.0.0.0": "127.0.0.1", "::": "::1"}.get(host, host)
        if ":" in browser_host:
            browser_host = f"[{browser_host}]"
        print(f"Open AgriSense at http://{browser_host}:{port}/", flush=True)
        config = uvicorn.Config("backend.main:app", host=host, port=port)
        uvicorn.Server(config).run(sockets=[listener])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, help="use a fixed port (defaults to 8000 when available)")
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

    serve(args.host, args.port)


if __name__ == "__main__":
    main()
