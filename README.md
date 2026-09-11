# CoachGPT4 — AI Personal Trainer & Nutrition Coach

CoachGPT4 is a Gen AI + Cloud Computing project that provides personalized fitness and nutrition guidance through a conversational AI coach.

The application can:

* Provide personalized fitness and wellness guidance
* Stream AI responses in real time
* Generate diet-specific meal plans
* Support vegan, vegetarian, and non-vegetarian diets
* Support weight loss, weight gain, and maintenance goals
* Track daily plan completion
* Provide light and dark themes

## 1. Architecture

```text
┌──────────────────────────┐
│      Frontend            │
│   HTML / CSS / JavaScript│
└────────────┬─────────────┘
             │ HTTP / SSE
             ▼
┌──────────────────────────┐
│      FastAPI Backend     │
│                          │
│  /api/chat               │
│  /api/meal-plan          │
│  /api/progress           │
│  /api/profile            │
└────────────┬─────────────┘
             │
             ▼
┌──────────────────────────┐
│       Groq API           │
│   openai/gpt-oss-120b    │
└──────────────────────────┘
```

* **Frontend:** Vanilla HTML, CSS, and JavaScript. No build step is required.
* **Backend:** FastAPI with Uvicorn.
* **LLM:** Groq API using the official Groq Python SDK.
* **Streaming:** Chat responses are streamed from the backend to the frontend using Server-Sent Events (SSE).
* **Deployment:** Docker container deployed on Render.

The Groq API key is stored only as a backend environment variable and is never exposed in the frontend.

## 2. AI Provider

CoachGPT4 uses Groq as its cloud-based LLM provider.

Current model:

```text
openai/gpt-oss-120b
```

The provider is configured using environment variables:

```env
LLM_PROVIDER=groq
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=openai/gpt-oss-120b
```

The API key should never be committed to GitHub.

## 3. Local Development

### Backend

From the project root:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn main:app --reload --port 8000
```

Create `backend/.env` with:

```env
LLM_PROVIDER=groq
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=openai/gpt-oss-120b
OLLAMA_MODEL=llama3.2
```

Then open:

```text
http://127.0.0.1:8000
```

FastAPI serves both the frontend and backend from the same application.

## 4. Docker

The application includes a Dockerfile for containerized deployment.

Build the image:

```bash
docker build -t coachgpt4 ./backend
```

Run the container:

```bash
docker run -p 8000:8000 --env-file ./backend/.env coachgpt4
```

The application will be available at:

```text
http://localhost:8000
```

## 5. Deployment on Render

CoachGPT4 can be deployed as a Docker Web Service on Render.

Deployment configuration:

* **Repository:** `Sananda-12/CoachGPT4`
* **Environment:** Docker
* **Port:** `8000`
* **LLM provider:** Groq

The following environment variables must be added in Render:

```text
LLM_PROVIDER=groq
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=openai/gpt-oss-120b
OLLAMA_MODEL=llama3.2
```

The actual `GROQ_API_KEY` should be entered directly into Render's environment variable settings and must not be uploaded to GitHub.

Render provides the deployed application with a public HTTPS URL.

## 6. Main Features

### AI Chat

Users can communicate with CoachGPT4 through a conversational interface.

The backend:

1. Receives the user's message.
2. Adds the user's profile context.
3. Sends the request to the Groq API.
4. Streams the generated response back to the frontend using SSE.

### Meal Planner

The meal planner generates a one-day meal plan based on:

* Diet preference
* Fitness goal

Supported diets:

```text
Vegan
Vegetarian
Non-vegetarian
```

Supported goals:

```text
Weight loss
Weight gain
Maintain
```

The generated plan contains meals, calories, protein information, and a daily total.

### Daily Progress

Users can mark parts of their daily plan as completed. The application calculates and displays their progress.

### Theme

The interface supports both:

```text
Light mode
Dark mode
```

## 7. Project Structure

```text
CoachGPT4/
├── backend/
│   ├── main.py
│   ├── requirements.txt
│   ├── Dockerfile
│   ├── .env.example
│   └── static/
│       ├── index.html
│       ├── style.css
│       └── app.js
├── .gitignore
├── README.md
├── compose.yaml
└── served-app.js
```

## 8. Security

The Groq API key is kept server-side.

The project uses:

```text
.env
```

for local secrets, while:

```text
.env.example
```

contains only example configuration.

`.env` is included in `.gitignore` so that the API key is not committed to GitHub.

## 9. Gen AI Implementation

### Personalized Context

The user's profile information, including goal, diet, experience, and available equipment, is provided to the AI when generating responses.

This allows the coach to provide more relevant recommendations.

### Prompt Engineering

The application uses system instructions to define the CoachGPT persona, response style, personalization requirements, and safety boundaries.

### Structured Meal Plans

Meal-plan generation uses a structured format so that the backend can process the AI response and display the information in the application's meal cards.

### Streaming

The `/api/chat` endpoint uses Server-Sent Events to stream AI-generated content progressively to the frontend.

This allows users to see the response as it is generated instead of waiting for the complete response.

## 10. Future Improvements

Possible future improvements include:

* Persistent database storage
* User authentication
* More detailed progress analytics
* Additional meal-planning options
* Custom workout generation
* Production monitoring
* Custom domain
* Improved error handling and rate-limit management
