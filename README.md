# CoachGPT — AI Personal Trainer & Nutrition Coach

A Gen AI + Cloud Computing course project: a conversational fitness coach
persona that gives streamed AI workout advice, form tips and motivation,
generates diet-specific meal plans (vegan / vegetarian / non-vegetarian) for
both weight loss and weight gain goals, and tracks how much of each day's
plan the user actually completed.

## 1. Architecture

```
┌─────────────────────┐        HTTPS / SSE        ┌──────────────────────────┐
│   Frontend (SPA)     │  ───────────────────────▶ │   FastAPI backend         │
│  HTML / CSS / JS     │  ◀─────────────────────── │   (Docker container)      │
│  dark & light theme  │      streamed tokens       │                          │
└─────────────────────┘                             │  /api/chat  (streaming)  │
                                                      │  /api/meal-plan          │
                                                      │  /api/progress           │
                                                      │  /api/profile            │
                                                      └───────────┬──────────────┘
                                                                  │
                                                                  ▼
                                                      ┌──────────────────────────┐
                                                      │   Anthropic Claude API    │
                                                      │   (claude-sonnet-4-6)     │
                                                      └──────────────────────────┘
```

- **Frontend**: vanilla HTML/CSS/JS (no build step needed) — onboarding flow,
  chat view with token-by-token streaming, meal planner, and a progress
  tracker with a circular completion ring. Theme toggle switches CSS custom
  properties, no page reload.
- **Backend**: FastAPI. Holds the Anthropic API key server-side only, streams
  chat replies via Server-Sent Events, requests structured JSON for meal
  plans, and stores profile/progress data (in-memory by default — swap for
  DynamoDB/Postgres for real persistence, see §5).
- **LLM**: Claude, called through the official `anthropic` Python SDK.

## 2. Running for free (no Anthropic billing required)

The backend supports three interchangeable LLM providers via one environment
variable, `LLM_PROVIDER`, so you can build and demo the whole app at $0 and
only pay for the Anthropic API if/when you actually want Claude-quality
responses for a final submission.

| `LLM_PROVIDER` | Cost | Setup |
|---|---|---|
| `mock` (default) | Free, forever | Nothing to install — canned but realistic responses, simulated streaming |
| `ollama` | Free, forever | Install [Ollama](https://ollama.com), run `ollama pull llama3.2` — real generative AI running on your machine |
| `anthropic` | Paid | Requires an `ANTHROPIC_API_KEY` with billing enabled |

Set it in `backend/.env` (or as a Docker Compose env var, see §3):
```
LLM_PROVIDER=mock
```

## 3. Local development

### Backend
```bash
cd backend
python -m venv venv && source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env        # optional: it defaults to free mock mode, no API key needed
uvicorn main:app --reload --port 8000
```

On Windows PowerShell, the equivalent is:
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python -m uvicorn main:app --reload --port 8000
```
`LLM_PROVIDER=mock` is the default and uses the app's built-in data, so do
not add an Anthropic key unless you deliberately want to use Claude.

### Frontend
The frontend is static — just open `frontend/index.html` in a browser, or
serve it so `fetch` calls behave consistently:
```bash
cd frontend
python -m http.server 5500
```
Then visit `http://localhost:5500`. The frontend auto-detects `localhost`
and points requests at `http://localhost:8000`.

## 4. Run with Docker (single container, matches production)

**Free (mock or Ollama):**
```bash
docker compose up --build          # LLM_PROVIDER defaults to "mock" — $0, no keys
```
To use a real local model instead:
```bash
ollama pull llama3.2                # once, on your host machine (not in Docker)
ollama serve                        # if it isn't already running
LLM_PROVIDER=ollama docker compose up --build
```

**Paid (real Claude):**
```bash
export ANTHROPIC_API_KEY=sk-ant-...
LLM_PROVIDER=anthropic docker compose up --build
```

Visit `http://localhost:8000` — FastAPI serves the frontend as static files
and the API from the same origin, so there's nothing else to configure.

## 5. Deploying to AWS

The simplest path for a course deployment is **AWS App Runner**, since it
builds directly from a Dockerfile / ECR image and handles HTTPS, scaling, and
load balancing for you. (Elastic Beanstalk or ECS Fargate are equally valid
if your course specifically asks for them — the same Docker image works for
all three.)

### Option A — AWS App Runner (recommended, simplest)
1. **Push the image to Amazon ECR**
   ```bash
   aws ecr create-repository --repository-name coachgpt
   aws ecr get-login-password --region <region> | docker login --username AWS --password-stdin <account-id>.dkr.ecr.<region>.amazonaws.com
   docker build -t coachgpt .
   docker tag coachgpt:latest <account-id>.dkr.ecr.<region>.amazonaws.com/coachgpt:latest
   docker push <account-id>.dkr.ecr.<region>.amazonaws.com/coachgpt:latest
   ```
2. **Create the App Runner service**
   - Console → App Runner → Create service → "Container registry" → select
     the ECR image you just pushed.
   - Port: `8000`.
   - Add environment variable `ANTHROPIC_API_KEY` (mark as a secret via
     AWS Secrets Manager if you want it out of plaintext config).
   - Deploy. App Runner gives you a public HTTPS URL immediately.

### Option B — ECS Fargate (if your course wants a VPC-based deployment)
1. Push the same image to ECR (steps above).
2. Create an ECS cluster (Fargate launch type).
3. Task definition: 1 container, port 8000, env var `ANTHROPIC_API_KEY`
   sourced from **Secrets Manager** (recommended over plaintext).
4. Service behind an **Application Load Balancer** (ALB) on port 443 with an
   ACM certificate, target group forwarding to container port 8000.
5. Security group: ALB allows 443 inbound from the internet; task allows
   inbound only from the ALB's security group.

### Option C — EC2 (manual, good for showing "raw cloud" skills in a report)
```bash
# on the EC2 instance (Amazon Linux 2023)
sudo yum install -y docker
sudo systemctl start docker
sudo docker build -t coachgpt .
sudo docker run -d -p 80:8000 -e ANTHROPIC_API_KEY=sk-ant-... coachgpt
```
Attach an Elastic IP and open port 80 in the instance's security group.

## 6. Making it production-grade (good "future work" section for your report)

- Swap the in-memory `PROGRESS_STORE` / `PROFILE_STORE` dicts in `main.py`
  for **DynamoDB** (serverless, pairs naturally with App Runner/Lambda) or
  **RDS Postgres** if you want relational queries for analytics.
- Put the Anthropic API key in **AWS Secrets Manager** instead of a plain
  environment variable.
- Add real user auth (Cognito) instead of the current anonymous
  `session_id` model.
- Put **CloudFront** in front of App Runner for edge caching of static
  assets and a custom domain.
- Add **CloudWatch** alarms on the `/api/health` endpoint for uptime
  monitoring.

## 7. Project structure

```
coachgpt/
├── backend/
│   ├── main.py            # FastAPI app: chat streaming, meal plans, progress
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── index.html
│   ├── style.css           # dark/light theme via CSS custom properties
│   └── app.js
├── Dockerfile
├── docker-compose.yml
└── README.md
```

## 8. Prompt engineering notes (for your report's "Gen AI" section)

- **Persona lock**: the system prompt fixes CoachGPT's identity, tone, and
  safety boundary ("never diagnose, refer to a doctor for injuries") so it
  can't be steered off-brand mid-conversation.
- **Context injection**: the user's stored profile (goal, diet, experience,
  equipment) is appended to the system prompt server-side on every request,
  so the model doesn't need to be re-told on each turn — this is what makes
  responses feel personalized rather than generic.
- **Structured output**: the meal planner prompt forces strict JSON with an
  explicit schema and "no markdown, no prose" instruction, so the backend
  can reliably parse it into UI cards instead of freeform text.
- **Streaming**: `/api/chat` uses the Anthropic SDK's `.stream()` context
  manager and re-emits each token as a Server-Sent Event, so the frontend
  can render the reply progressively instead of waiting for the full
  response.
