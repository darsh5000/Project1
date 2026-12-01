import argparse

from . import cli, web
from .config import MODELS

p = argparse.ArgumentParser(prog="chatbot", description="Amazon Bedrock chatbot")
p.add_argument("mode", choices=["cli", "web"], nargs="?", default="cli")
p.add_argument("--model", help=f"friendly name ({', '.join(MODELS)}) or any Bedrock model/profile ID")
p.add_argument("--port", type=int, default=8080)
a = p.parse_args()
cli.run(a.model) if a.mode == "cli" else web.run(a.model, port=a.port)
