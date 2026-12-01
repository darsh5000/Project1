# chat2_

Local single-user chat on Amazon Bedrock (Converse API, `us-east-2`). Saved conversations, per-chat model
picker, persona file as system prompt. Python 3.9+ and `boto3[crt]`; no other dependencies.

```bash
pip install -r ../requirements.txt     # boto3[crt]
aws login --region us-east-2 --profile project-one-test
python3 server.py                      # then open http://127.0.0.1:8091/
```

- Profile/Region: `AWS_PROFILE`, `AWS_REGION` (defaults `project-one-test`, `us-east-2`).
- Models: edit `BUILTIN_MODELS` in `server.py`, or set `BEDROCK_MODEL` (default) / `BEDROCK_MODELS` (comma list).
  Any Converse-compatible model ID or inference profile works. `BEDROCK_MAX_TOKENS` defaults to 4096.
- Persona: copy `persona.example.md` to `persona.md` (git-ignored).
- Chats are JSON files in `chats/` (git-ignored). Only `chat.html` is served; no other file is reachable.
