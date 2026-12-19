"""CLI entry points: API server and offline demo."""

from __future__ import annotations

import argparse
import sys

from enterprise_agent_runtime.config import get_settings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ear")
    sub = parser.add_subparsers(dest="cmd", required=True)
    serve = sub.add_parser("serve", help="Run the FastAPI service")
    serve.add_argument("--host", default=None)
    serve.add_argument("--port", type=int, default=None)
    sub.add_parser("demo", help="Run the offline end-to-end demo")
    sub.add_parser("eval", help="Run retrieval evaluation on the sample dataset")
    args = parser.parse_args(argv)
    if args.cmd == "serve":
        import uvicorn

        settings = get_settings()
        uvicorn.run(
            "enterprise_agent_runtime.app:app",
            host=args.host or settings.api_host,
            port=args.port or settings.api_port,
            reload=False,
        )
        return 0
    if args.cmd == "demo":
        from enterprise_agent_runtime.demo import main as demo_main

        return demo_main([])
    if args.cmd == "eval":
        from enterprise_agent_runtime.eval.runner import main as eval_main

        return eval_main([])
    return 1


def demo_main() -> int:
    from enterprise_agent_runtime.demo import main as run

    return run([])


if __name__ == "__main__":
    sys.exit(main())
