#!/bin/bash
# Runs once when the server starts (cloud-init), like Level 3.
# Installs the app from GitHub and runs it behind nginx on port 80.
set -euxo pipefail

dnf -y upgrade
dnf -y install nginx git python3-pip

# --- the app ---
git clone ${repo_url} /opt/flightask
python3 -m venv /opt/flightask/.venv
/opt/flightask/.venv/bin/pip install -r /opt/flightask/requirements.txt
useradd --system --no-create-home flightask || true

cat > /etc/systemd/system/flightask.service <<'EOF'
[Unit]
Description=FlightAsk - AI flight assistant
After=network-online.target

[Service]
User=flightask
WorkingDirectory=/opt/flightask
Environment=AWS_REGION=${region}
Environment=AI_PROVIDER=${ai_provider}
Environment=GEMINI_MODEL=${gemini_model}
Environment=BEDROCK_MODEL_ID=${bedrock_model_id}
Environment=GEMINI_API_KEY_PARAM=${param_prefix}/gemini-api-key
Environment=SWEDAVIA_API_KEY_PARAM=${param_prefix}/swedavia-api-key
ExecStart=/opt/flightask/.venv/bin/gunicorn --workers 1 --threads 4 --timeout 60 --bind 127.0.0.1:8000 app.main:app
Restart=always

[Install]
WantedBy=multi-user.target
EOF

# --- nginx in front: port 80 -> the app on 127.0.0.1:8000 ---
cat > /etc/nginx/nginx.conf <<'EOF'
user nginx;
worker_processes auto;
events { worker_connections 1024; }
http {
  server_tokens off;
  server {
    listen 80 default_server;
    client_max_body_size 16k;
    location / {
      proxy_pass http://127.0.0.1:8000;
      proxy_set_header Host $host;
      proxy_set_header X-Real-IP $remote_addr;
      proxy_read_timeout 60s;
    }
  }
}
EOF

systemctl daemon-reload
systemctl enable --now flightask
systemctl enable --now nginx
