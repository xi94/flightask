#!/usr/bin/env bash
# Stores the API keys encrypted in AWS SSM Parameter Store (SecureString).
# The keys are typed hidden (read -s), so they never show on screen,
# never end up in the shell history and are never written to a file.
set -euo pipefail
export AWS_PAGER=""
REGION="${AWS_REGION:-eu-north-1}"

store() {
  local name="$1" label="$2" value
  read -rsp "$label (hidden, Enter to skip): " value; echo
  if [ -z "$value" ]; then echo "  skipped"; return; fi
  aws ssm put-parameter --region "$REGION" --name "$name" --type SecureString \
    --value "$value" --overwrite --query Version --output text | sed 's/^/  saved, version /'
}

store /flightask/swedavia-api-key "Swedavia API key"
store /flightask/gemini-api-key   "Gemini API key"
