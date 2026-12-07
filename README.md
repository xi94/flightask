# FlightAsk – an AI flight assistant for Swedish airports

Ask a question in plain English or Swedish – *"Which flights from London land at Arlanda tonight?"* –
and get an answer based on **live data** from Swedavia's FlightInfo API.

An AI model (**Google Gemini**) reads the question, decides which flights to look up, our code fetches
them from Swedavia, and the model writes the answer. The app runs on an **AWS EC2** web server built
with **Terraform** (APL project 2026 – GenAI assignment).

See [docs/PLAN.md](docs/PLAN.md) for the plan and design, and [docs/DEVLOG.md](docs/DEVLOG.md) for problems and solutions.

## How it works

```mermaid
sequenceDiagram
    participant U as Browser
    participant S as Flask app (AWS EC2)
    participant G as Gemini API (AI model)
    participant A as Swedavia API
    U->>S: POST /api/ask "Flights from London tonight?"
    S->>G: question + function "get_flights"
    G-->>S: functionCall: ARN, arrivals, today, city=London
    S->>A: GET /ARN/arrivals/2026-12-07
    A-->>S: all arrivals (JSON)
    S->>G: filtered flights (London, compact)
    G-->>S: "Two flights from London land tonight: ..."
    S-->>U: answer
```

The AI model never sees the Swedavia key and never calls the internet itself. It can only ask for the
one function, `get_flights`, and our code decides what is actually sent.

## Code

| File | What it does |
|---|---|
| `app/main.py` | Flask web server: the page, `/api/ask`, input checks and rate limiting |
| `app/assistant.py` | The AI part: function calling with Gemini (or AWS Bedrock, `AI_PROVIDER=bedrock`) |
| `app/swedavia.py` | Swedavia API client, filtering, UTC → Swedish time |
| `app/static/index.html` | The chat page |
| `infra/` | Terraform: EC2, security group, IAM role, user-data that installs the app |
| `scripts/` | `set-secrets.sh` stores the keys in AWS, `run-local.sh` runs the app on your computer |
| `tests/` | Tests with saved real API data and fake AI services – no account or key needed |

## Run locally

```bash
aws login --remote                 # AWS access (the keys are read from SSM)
bash scripts/set-secrets.sh        # once: type the Swedavia and Gemini keys (hidden)
bash scripts/run-local.sh          # then open http://localhost:5000
~/.venvs/flightask/bin/python -m pytest   # tests
```

## Deploy to AWS

```bash
cd infra
cat > terraform.tfvars <<EOF
aws_owner = "pontus"
ssh_cidr  = "$(curl -s https://checkip.amazonaws.com)/32"
EOF
terraform init && terraform apply   # prints the public URL
terraform destroy                   # remove everything afterwards
```

## Security and cost

- **No secrets in Git or Terraform:** both API keys live in SSM Parameter Store (SecureString). The server reads them through its IAM role.
- **Least privilege:** the IAM role can only read `/flightask/*` parameters (and call Bedrock only if `ai_provider = "bedrock"`).
- **Network:** port 80 is open to everyone, SSH (22) only to the owner's IP.
- **Abuse limits:** 300 characters per question, 6 questions per minute per visitor, 300 per day for the whole site, max 4 lookups per question.
- **Safe output:** the page shows answers with `textContent`, so text from the model or the API can never run as HTML.
- **Privacy:** questions are sent to Google Gemini; the page tells visitors not to write personal details.
