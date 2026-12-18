"""Run the XorMM explorer or export a standalone replay."""
import argparse
from http.server import HTTPServer

from xormm.paths import DEMOS
from xormm.web import Handler, page


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", action="store_true", help="generate demos/explorer.html and exit")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if args.export:
        DEMOS.mkdir(exist_ok=True)
        target = DEMOS / "explorer.html"
        target.write_text(page(replay=True))
        print(target)
    else:
        try:
            server = HTTPServer(("127.0.0.1", args.port), Handler)
        except PermissionError:
            raise SystemExit("Local listening ports are blocked. Open demos/explorer.html for replay mode.")
        with server as httpd:
            print(f"Open http://127.0.0.1:{httpd.server_port}/   (Ctrl+C to stop)", flush=True)
            try:
                httpd.serve_forever()
            except KeyboardInterrupt:
                pass


if __name__ == "__main__":
    main()
