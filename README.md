# Project1
NewStuff -test

Will be adding connectors.

# Bedrock Chatbot

Multi-turn chatbot using the Amazon Bedrock **Converse** API (boto3), region `us-east-2`.

```bash
pip install -r requirements.txt     # boto3[crt] is needed for `aws login` credentials
python3 -m chatbot cli              # terminal chat (/reset, /quit)
python3 -m chatbot web --port 8080  # web UI at http://127.0.0.1:8080
```

Uses the AWS CLI profile `project-one-test` (override with `AWS_PROFILE`; Region with `AWS_REGION`).
Credentials from `aws login` last 12 hours; re-run `aws login --profile project-one-test` when expired.

## Swapping models
- `--model nova-pro` (friendly names in `chatbot/config.py` `MODELS`), a raw model/inference-profile ID,
  or `BEDROCK_MODEL_ID`. Any Converse-compatible model works unchanged.
- `FALLBACK_MODELS` in `config.py` are tried if the primary model is unavailable.

## IAM
The role/user needs `bedrock:InvokeModel` (and `bedrock:InvokeModelWithResponseStream` if you add streaming).
Cross-Region `us.` profiles need it on the inference profile and on the underlying foundation models in each
destination Region. Least-privilege example:

```json
{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Action":"bedrock:InvokeModel",
 "Resource":["arn:aws:bedrock:*:*:inference-profile/us.amazon.nova-*","arn:aws:bedrock:*::foundation-model/amazon.nova-*"]}]}
```

## Layout
`config.py` (settings, model registry) · `bedrock_client.py` (Converse wrapper, adaptive retry, fallback) ·
`conversation.py` (history) · `errors.py` (throttling/unavailable/access errors → friendly messages) ·
`cli.py`, `web.py` (interfaces).
