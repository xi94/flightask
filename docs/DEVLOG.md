# Development log

Write a line **every time** something goes wrong and how it was solved.

## Problems & solutions – summary

| # | Problem | Solution |
|---|---|---|
| 1 | The tool-use test failed although the code was right | The fake AI client stored a reference to the message list, which the loop kept changing; it now stores a copy |
| 2 | AWS Bedrock could not be used: every model had a quota of 0 tokens per day, and Claude was "not available for this account" | Switched to the Google Gemini API (free tier). The code supports both, chosen with `AI_PROVIDER` |
| 3 | The old Level 3 security group only allowed port 80 from my own IP, but the site must be public | Terraform creates an own security group: HTTP from everywhere, SSH only from my IP |
| 4 | First live test: every question gave "error 503" | Gemini's main model was overloaded. Added a retry and a fallback model list; the faster `flash-lite` model is now first |

---

## Phase 1 – Research

*2026-12-07*
- Chose a flight assistant: it reuses the Swedavia API from the reverse-engineering task, and the AI is needed to turn free-text questions into API lookups.
- First choice of AI: AWS Bedrock, so the server could use an IAM role instead of an external AI key.

### 2. Bedrock quota was 0
*2026-12-07*
- **Problem:** `ThrottlingException: Too many tokens per day` on the very first call, for Amazon Nova, OpenAI, Qwen and Mistral models. Claude models: `AccessDeniedException: ... not available for this account`.
- **Investigation:** Service Quotas showed *"Model invocation max tokens per day"* = **0** for every model, and *Adjustable = False*. The limit was not used up – it was zero from the start. New AWS accounts on the free plan get these limits.
- **Solution:** the assignment allows Google Gemini, which has a free tier and supports function calling. `assistant.py` now has a `GeminiAssistant` and keeps the `BedrockAssistant`, so Bedrock can be used again later by changing one setting. The Gemini key is stored in SSM Parameter Store just like the Swedavia key.
- **Lesson:** check quotas and access with one small test call *before* building on a cloud service.

## Phase 2 – Implementation

### 1. Tool-use test failed
*2026-12-07*
- **Problem:** `KeyError: 'toolResult'` in the test that checks the flight data is sent back to the model.
- **Cause:** the fake client saved the `messages` list itself. The assistant loop appends the model's final answer to the same list afterwards, so the test looked at the wrong message.
- **Solution:** the fake client saves `copy.deepcopy(request)`. The app code was correct.

### 3. The website was not public
*2026-12-07*
- **Problem:** the Level 3 security group `level3.pontus` only allows port 80 and 22 from my own IP. Nobody else could open the site.
- **Solution:** `infra/security-group.tf` creates a security group just for FlightAsk: port 80 open to `0.0.0.0/0`, port 22 only from `ssh_cidr` (my IP). Opening SSH to everyone would be a security risk.

### 4. "The AI service answered with error 503"
*2026-12-07*
- **Problem:** the first test in the browser failed for every question.
- **Investigation:** both keys worked – Swedavia returned 257 flights, and Gemini accepted the key and model name. The log showed Gemini's answer: *"This model is currently experiencing high demand"* (503). A direct test showed `gemini-flash-latest` gave 503 while `gemini-flash-lite-latest` answered in 0.5 s.
- **Solution:** `GEMINI_MODEL` is now a list. On 500/503 or a network error the app waits 1.5 s and tries once more, then moves to the next model; on 429 (free quota used up) it moves on directly, because each model has its own quota. `flash-lite` is first: it answered the test questions correctly in about 2.5 s. A new test checks the fallback.
- **Lesson:** an external API can be down even when your own code is right – plan for it.

## Phase 3 – Completion

*2026-12-07*
- Code pushed to the public GitHub repo, so the server can clone it without a login.
- `terraform plan` → 8 resources to add (IAM role, policy, instance profile, security group + 3 rules, EC2). `terraform apply` took about 30 seconds.
- user-data installed nginx, Python and the app; `/health` answered about 50 seconds after the server was created.
- Tested on the public URL:
  - *"Which flights arrive at Arlanda from London tonight?"* → five flights, lookup `ARN, arrivals, London, 18:00–23:59`.
  - *"Går det något flyg från Bromma till Visby i morgon?"* → answered in Swedish, two flights, lookup `BMA, departures, Visby, tomorrow`.
  - *"Write me a poem about cats"* → politely refused, no lookup (stays on topic).

---

## Questions answered during the project
- **Which IAM action does the Bedrock Converse API need?** `bedrock:InvokeModel`.
- **How does Gemini function calling work?** The model answers with a `functionCall` part; we run it and send back a `functionResponse` part. The model's own turn must be sent back unchanged (it can contain a `thoughtSignature`).
