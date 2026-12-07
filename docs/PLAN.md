# FlightAsk – project plan

> APL project 2026 – *Build an AI application with Generative AI and host it on AWS*.
> All documentation and the video are in **English** (course requirement).

## 1. Goal

Build an application where generative AI is the **core** of the solution, and run it on AWS so it can
be used through a public link. The assignment says to use **Level 3** to build the web server.

**Idea:** a flight assistant. Swedavia's FlightInfo API has live data for Sweden's ten state-owned
airports, but it can only be searched by airport, direction and date. Travellers ask questions like
*"Is my flight from London late?"*. The AI model turns the question into API lookups and the data back
into a short answer. Without the AI the app cannot answer anything – it is not an add-on.

This builds on the earlier reverse-engineering task, where the same API was used from a Rust terminal app.

## 2. Requirements → solution

| Requirement | Solution |
|---|---|
| Clear use case | Answer travellers' questions about arrivals and departures |
| GenAI as a central part | Google Gemini with *function calling*: it plans the lookup and writes the answer |
| Hosted on AWS, public link | EC2 `t3.micro` built with Terraform (Level 3/4 code), nginx on port 80 |

## 3. Tech choices

| Need | Choice | Why |
|---|---|---|
| AI model | Google Gemini API (`gemini-flash-lite-latest`, fallback `gemini-flash-latest`) | Free tier, supports function calling. First choice was AWS Bedrock, but the new AWS account has a quota of 0 tokens (see DEVLOG #2); Bedrock is still supported with `AI_PROVIDER=bedrock` |
| Web server | Python + Flask, gunicorn, nginx | Small and easy to install from user-data; Python is pre-installed on Amazon Linux |
| HTTP to Swedavia | `requests` | Simple |
| Infrastructure | Terraform | Same as Level 3–4: AMI and subnet are looked up dynamically; plus an IAM role and an own security group |
| Secrets | SSM Parameter Store (SecureString) | The key is encrypted and never in Git or Terraform state |

## 4. Design

**Function calling (tool use).** The model gets one function, `get_flights(airport, direction, date, city?, flight_number?, airline?, time_from?, time_to?)`.
Our code runs it: calls Swedavia, removes deleted flights, converts UTC to Swedish time, filters, and
sends at most 40 compact flights back. Small results keep answers fast and cheap.

**System prompt** tells the model today's date and time, the ten airports, to always use the tool
instead of guessing, and to answer in the question's language.

**Safety and cost limits:** max 300 characters per question, 6 questions/minute per visitor,
300/day in total, max 4 tool rounds per question.

**Secrets:** both API keys are stored by hand in SSM Parameter Store as SecureString
(`scripts/set-secrets.sh`, typed hidden). The EC2 IAM role may only read `/flightask/*`.

**Network:** an own security group – HTTP open to everyone (the link must be public), SSH only from the owner's IP.

## 5. Timeline (the four documentation phases)

| Phase | Work |
|---|---|
| **1. Research** | Read the assignment, choose the idea, check which Bedrock models the account can use, reuse the Swedavia API knowledge |
| **2. Implementation** | `swedavia.py` → `assistant.py` → `main.py` → page → tests → Terraform with IAM role |
| **3. Completion** | Deploy with Terraform, test the public URL with real questions, README |
| **4. Summary** | Problems and solutions from `DEVLOG.md`, conclusion, record the video |

## 6. Video plan (at least 4 minutes, English)

1. **0:00–0:30** Purpose: an AI assistant for live flight data, hosted on AWS.
2. **0:30–1:15** Research: the assignment, why function calling, the Bedrock quota problem and the switch to Gemini.
3. **1:15–3:00** Code walk-through (`swedavia.py` → `assistant.py` → `main.py` → `infra/`) and a live demo on the public URL.
4. **3:00–4:15** Problems and solutions from the DEVLOG, security/cost limits, conclusion.
