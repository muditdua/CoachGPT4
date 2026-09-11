"""
CoachGPT4 — AI Personal Trainer Backend

FastAPI server for AI fitness and meal coaching.

LLM providers:
- mock   -> local canned responses
- ollama -> local Ollama model
- groq   -> Groq cloud API

Security:
The Groq API key lives only on the backend in the environment.
It is never sent to the frontend.
"""

import os
import json
import time
import uuid
import random
import re

from datetime import date
from typing import Optional, Literal

import requests

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles

from pydantic import BaseModel
from dotenv import load_dotenv


# ---------------------------------------------------------------------------
# Optional LLM packages
# ---------------------------------------------------------------------------

try:
    from groq import Groq
except ImportError:
    Groq = None

try:
    import anthropic
except ImportError:
    anthropic = None


# ---------------------------------------------------------------------------
# Environment
# ---------------------------------------------------------------------------

load_dotenv()

LLM_PROVIDER = os.environ.get("LLM_PROVIDER", "mock").lower()

# Groq
GROQ_API_KEY = os.environ.get("GROQ_API_KEY")
GROQ_MODEL = os.environ.get(
    "GROQ_MODEL",
    "llama-3.3-70b-versatile"
)

# Ollama
OLLAMA_HOST = os.environ.get(
    "OLLAMA_HOST",
    "http://localhost:11434"
)

OLLAMA_MODEL = os.environ.get(
    "OLLAMA_MODEL",
    "llama3.2"
)

# Anthropic kept as an optional legacy provider
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY")
ANTHROPIC_MODEL = os.environ.get(
    "ANTHROPIC_MODEL",
    "claude-sonnet-4-6"
)


# ---------------------------------------------------------------------------
# LLM clients
# ---------------------------------------------------------------------------

groq_client = None

if GROQ_API_KEY and Groq:
    groq_client = Groq(api_key=GROQ_API_KEY)


anthropic_client = None

if ANTHROPIC_API_KEY and anthropic:
    anthropic_client = anthropic.Anthropic(
        api_key=ANTHROPIC_API_KEY
    )


# ---------------------------------------------------------------------------
# Startup information
# ---------------------------------------------------------------------------

print(f"CoachGPT starting with LLM_PROVIDER={LLM_PROVIDER}")

if LLM_PROVIDER == "groq":
    if not GROQ_API_KEY:
        print("WARNING: LLM_PROVIDER=groq but GROQ_API_KEY is not set.")

    if Groq is None:
        print(
            "WARNING: LLM_PROVIDER=groq but the 'groq' package is not installed."
        )


# ---------------------------------------------------------------------------
# FastAPI
# ---------------------------------------------------------------------------

app = FastAPI(title="CoachGPT4 API")


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# In-memory stores
# ---------------------------------------------------------------------------

PROGRESS_STORE: dict[str, dict[str, dict]] = {}

PROFILE_STORE: dict[str, dict] = {}


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class Profile(BaseModel):
    session_id: str

    goal: Literal[
        "weight_loss",
        "weight_gain",
        "maintenance"
    ]

    diet: Literal[
        "vegan",
        "vegetarian",
        "non_vegetarian"
    ]

    experience: Literal[
        "beginner",
        "intermediate",
        "advanced"
    ]

    equipment: Literal[
        "none",
        "home_basic",
        "full_gym"
    ]

    daily_calorie_target: Optional[int] = None
    notes: Optional[str] = None


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    session_id: str
    messages: list[ChatMessage]


class MealPlanRequest(BaseModel):
    session_id: str

    goal: Literal[
        "weight_loss",
        "weight_gain",
        "maintenance"
    ]

    diet: Literal[
        "vegan",
        "vegetarian",
        "non_vegetarian"
    ]

    calorie_target: Optional[int] = None


class ProgressEntry(BaseModel):
    session_id: str
    entry_date: Optional[str] = None

    goal_percent_complete: int

    workout_done: bool

    meal_plan_followed: bool

    mood_note: Optional[str] = None


# ---------------------------------------------------------------------------
# System prompt
# ---------------------------------------------------------------------------

def build_system_prompt(
    profile: Optional[dict]
) -> str:

    base = (
        "You are CoachGPT, a certified, encouraging AI personal trainer "
        "and nutrition guide. "
        "You give safe, practical workout plans, exercise form cues, "
        "nutrition guidance, and motivation. "
        "You NEVER give medical diagnoses. "
        "For injuries or medical conditions, recommend seeing a doctor "
        "or physiotherapist. "
        "Keep responses structured, concise, and actionable using short "
        "headers and bullet points where helpful. "
        "Always pay close attention to the user's latest message and "
        "directly address every preference, constraint, or modification "
        "they mention. "
        "Do not ignore a newly stated preference just because an earlier "
        "message asked for something different. "
        "When the user asks for budget-friendly or Indian "
        "household-friendly food, prefer affordable ingredients commonly "
        "available in Indian households such as rice, dal, roti, atta, "
        "potatoes, seasonal vegetables, chickpeas, rajma, eggs, curd, "
        "paneer, peanuts, and other widely available local ingredients. "
        "Avoid unnecessarily expensive ingredients, supplements, "
        "imported foods, or specialty products. "
        "When a user asks about meals, nutrition, or meal prep, answer "
        "that request directly with diet-appropriate practical food "
        "guidance instead of redirecting to a workout. "
        "When creating workouts, respect the user's goal, experience "
        "level, and available equipment."
    )

    if profile:
        base += (
            "\n\nUser profile:\n"
            f"- Goal: {profile.get('goal')}\n"
            f"- Diet: {profile.get('diet')}\n"
            f"- Experience: {profile.get('experience')}\n"
            f"- Equipment available: {profile.get('equipment')}\n"
            "Tailor every workout and nutrition suggestion to this profile."
        )

    return base


# ---------------------------------------------------------------------------
# Exercise dataset
# ---------------------------------------------------------------------------

EQUIPMENT_RANK = {
    "none": 0,
    "home_basic": 1,
    "full_gym": 2
}


EXERCISE_LIBRARY = [

    {
        "name": "Bodyweight Squat",
        "equipment": "none",
        "goals": [
            "weight_loss",
            "maintenance",
            "weight_gain"
        ],
        "sets": 3,
        "reps": "15",
        "form_tip": (
            "Push your knees out over your toes, "
            "chest tall, weight in your heels."
        )
    },

    {
        "name": "Push-Up",
        "equipment": "none",
        "goals": [
            "weight_loss",
            "maintenance",
            "weight_gain"
        ],
        "sets": 3,
        "reps": "10-12",
        "form_tip": (
            "Keep a straight line from head to heels; "
            "lower until your chest nearly touches the floor."
        )
    },

    {
        "name": "Walking Lunges",
        "equipment": "none",
        "goals": [
            "weight_loss",
            "weight_gain"
        ],
        "sets": 3,
        "reps": "12 per leg",
        "form_tip": (
            "Front knee stays behind your toes; "
            "drop the back knee straight down."
        )
    },

    {
        "name": "Plank Hold",
        "equipment": "none",
        "goals": [
            "weight_loss",
            "maintenance"
        ],
        "sets": 3,
        "reps": "30-45 sec",
        "form_tip": (
            "Squeeze your glutes and brace your core "
            "so your hips don't sag."
        )
    },

    {
        "name": "Jumping Jacks",
        "equipment": "none",
        "goals": [
            "weight_loss"
        ],
        "sets": 3,
        "reps": "40 sec on / 20 sec off",
        "form_tip": "Land softly on the balls of your feet."
    },

    {
        "name": "Mountain Climbers",
        "equipment": "none",
        "goals": [
            "weight_loss"
        ],
        "sets": 3,
        "reps": "30 sec",
        "form_tip": (
            "Keep your hips low and drive your knees "
            "toward your chest quickly."
        )
    },

    {
        "name": "Dumbbell Goblet Squat",
        "equipment": "home_basic",
        "goals": [
            "weight_gain",
            "maintenance"
        ],
        "sets": 4,
        "reps": "10",
        "form_tip": (
            "Hold the dumbbell close to your chest, "
            "elbows pointing down."
        )
    },

    {
        "name": "Dumbbell Row",
        "equipment": "home_basic",
        "goals": [
            "weight_gain",
            "maintenance"
        ],
        "sets": 4,
        "reps": "10 per arm",
        "form_tip": (
            "Pull your elbow straight back and squeeze "
            "your shoulder blade at the top."
        )
    },

    {
        "name": "Dumbbell Shoulder Press",
        "equipment": "home_basic",
        "goals": [
            "weight_gain"
        ],
        "sets": 3,
        "reps": "10",
        "form_tip": (
            "Avoid arching your lower back; "
            "press straight overhead."
        )
    },

    {
        "name": "Resistance Band Deadlift",
        "equipment": "home_basic",
        "goals": [
            "weight_gain",
            "weight_loss"
        ],
        "sets": 3,
        "reps": "12",
        "form_tip": (
            "Hinge at your hips and keep the band "
            "close to your shins."
        )
    },

    {
        "name": "Barbell Back Squat",
        "equipment": "full_gym",
        "goals": [
            "weight_gain",
            "maintenance"
        ],
        "sets": 4,
        "reps": "6-8",
        "form_tip": (
            "Brace your core hard before descending; "
            "knees track over your toes."
        )
    },

    {
        "name": "Barbell Bench Press",
        "equipment": "full_gym",
        "goals": [
            "weight_gain"
        ],
        "sets": 4,
        "reps": "6-8",
        "form_tip": (
            "Retract your shoulder blades and keep "
            "your feet planted for a stable base."
        )
    },

    {
        "name": "Lat Pulldown",
        "equipment": "full_gym",
        "goals": [
            "weight_gain",
            "maintenance"
        ],
        "sets": 3,
        "reps": "10",
        "form_tip": (
            "Lead with your elbows and avoid leaning "
            "back excessively."
        )
    },

    {
        "name": "Treadmill Intervals",
        "equipment": "full_gym",
        "goals": [
            "weight_loss"
        ],
        "sets": 6,
        "reps": "1 min fast / 2 min easy",
        "form_tip": (
            "Keep your torso upright; "
            "don't lean on the handrails."
        )
    },

    {
        "name": "Leg Press",
        "equipment": "full_gym",
        "goals": [
            "weight_gain",
            "weight_loss"
        ],
        "sets": 3,
        "reps": "12",
        "form_tip": (
            "Don't let your lower back round off "
            "the pad at the bottom."
        )
    },

    {
        "name": "Cable Row",
        "equipment": "full_gym",
        "goals": [
            "weight_gain",
            "maintenance"
        ],
        "sets": 3,
        "reps": "12",
        "form_tip": (
            "Keep your spine neutral and avoid "
            "using momentum to pull."
        )
    },

]


# ---------------------------------------------------------------------------
# Motivation
# ---------------------------------------------------------------------------

MOTIVATION_LINES = [

    (
        "You don't need to feel motivated to start — "
        "you just need to start for 5 minutes. "
        "Most days, once you begin, you won't want to stop."
    ),

    (
        "Progress isn't a straight line. "
        "A shorter workout today still beats no workout today."
    ),

    (
        "Think about how good you'll feel in 20 minutes, "
        "not how hard the first 2 minutes seem."
    ),

    (
        "Consistency beats intensity. "
        "Showing up tired still counts — "
        "you're still building the habit."
    ),

    (
        "You've already done the hardest part by opening this chat. "
        "Let's turn that into 10 minutes of movement."
    ),

]


# ---------------------------------------------------------------------------
# Meal dataset
# ---------------------------------------------------------------------------

MEAL_DATASET = {

    "vegan": {

        "weight_loss": {
            "calories_total": 1700,
            "meals": [
                {
                    "name": "Breakfast",
                    "items": [
                        "Oats with almond milk and berries"
                    ],
                    "calories": 300,
                    "protein_g": 10
                },
                {
                    "name": "Lunch",
                    "items": [
                        "Chickpea salad with lemon-tahini dressing"
                    ],
                    "calories": 450,
                    "protein_g": 18
                },
                {
                    "name": "Snack",
                    "items": [
                        "Apple with 1 tbsp peanut butter"
                    ],
                    "calories": 200,
                    "protein_g": 5
                },
                {
                    "name": "Dinner",
                    "items": [
                        "Tofu & vegetable stir-fry, "
                        "small portion brown rice"
                    ],
                    "calories": 550,
                    "protein_g": 24
                },
            ],
            "hydration_tip": (
                "Drink a glass of water before each meal — "
                "it helps with portion control."
            )
        },

        "maintenance": {
            "calories_total": 2000,
            "meals": [
                {
                    "name": "Breakfast",
                    "items": [
                        "Oats with almond milk, banana, chia seeds"
                    ],
                    "calories": 420,
                    "protein_g": 14
                },
                {
                    "name": "Lunch",
                    "items": [
                        "Chickpea & quinoa bowl",
                        "Mixed greens with olive oil"
                    ],
                    "calories": 620,
                    "protein_g": 22
                },
                {
                    "name": "Snack",
                    "items": [
                        "Handful of almonds",
                        "Apple"
                    ],
                    "calories": 260,
                    "protein_g": 7
                },
                {
                    "name": "Dinner",
                    "items": [
                        "Tofu stir-fry with brown rice"
                    ],
                    "calories": 700,
                    "protein_g": 28
                },
            ],
            "hydration_tip": (
                "Aim for 8-10 glasses of water; "
                "add a pinch of salt after sweaty workouts."
            )
        },

        "weight_gain": {
            "calories_total": 2500,
            "meals": [
                {
                    "name": "Breakfast",
                    "items": [
                        "Peanut butter banana oats",
                        "Soy milk smoothie"
                    ],
                    "calories": 620,
                    "protein_g": 22
                },
                {
                    "name": "Lunch",
                    "items": [
                        "Lentil & quinoa buddha bowl with avocado"
                    ],
                    "calories": 750,
                    "protein_g": 30
                },
                {
                    "name": "Snack",
                    "items": [
                        "Trail mix",
                        "Soy protein shake"
                    ],
                    "calories": 420,
                    "protein_g": 20
                },
                {
                    "name": "Dinner",
                    "items": [
                        "Tempeh stir-fry, extra rice, roasted vegetables"
                    ],
                    "calories": 710,
                    "protein_g": 32
                },
            ],
            "hydration_tip": (
                "Don't fill up on water right before meals — "
                "it can blunt appetite when bulking."
            )
        },
    },

    "vegetarian": {

        "weight_loss": {
            "calories_total": 1750,
            "meals": [
                {
                    "name": "Breakfast",
                    "items": [
                        "2 boiled eggs, sauteed spinach"
                    ],
                    "calories": 280,
                    "protein_g": 20
                },
                {
                    "name": "Lunch",
                    "items": [
                        "Paneer & vegetable salad, light dressing"
                    ],
                    "calories": 480,
                    "protein_g": 26
                },
                {
                    "name": "Snack",
                    "items": [
                        "Cottage cheese with cucumber"
                    ],
                    "calories": 180,
                    "protein_g": 16
                },
                {
                    "name": "Dinner",
                    "items": [
                        "Lentil soup, side salad"
                    ],
                    "calories": 560,
                    "protein_g": 24
                },
            ],
            "hydration_tip": (
                "Herbal tea between meals can help curb "
                "unnecessary snacking."
            )
        },

        "maintenance": {
            "calories_total": 2100,
            "meals": [
                {
                    "name": "Breakfast",
                    "items": [
                        "Greek yogurt with honey and berries",
                        "2 boiled eggs"
                    ],
                    "calories": 430,
                    "protein_g": 24
                },
                {
                    "name": "Lunch",
                    "items": [
                        "Paneer & vegetable wrap",
                        "Side salad"
                    ],
                    "calories": 640,
                    "protein_g": 28
                },
                {
                    "name": "Snack",
                    "items": [
                        "Cottage cheese with cucumber sticks"
                    ],
                    "calories": 220,
                    "protein_g": 18
                },
                {
                    "name": "Dinner",
                    "items": [
                        "Lentil dal, brown rice, sauteed spinach"
                    ],
                    "calories": 750,
                    "protein_g": 26
                },
            ],
            "hydration_tip": (
                "Sip water throughout the day rather than "
                "large amounts at once."
            )
        },

        "weight_gain": {
            "calories_total": 2600,
            "meals": [
                {
                    "name": "Breakfast",
                    "items": [
                        "3-egg vegetable omelette, "
                        "whole grain toast, cheese"
                    ],
                    "calories": 620,
                    "protein_g": 32
                },
                {
                    "name": "Lunch",
                    "items": [
                        "Paneer tikka bowl with rice and vegetables"
                    ],
                    "calories": 780,
                    "protein_g": 36
                },
                {
                    "name": "Snack",
                    "items": [
                        "Greek yogurt, granola, honey"
                    ],
                    "calories": 400,
                    "protein_g": 20
                },
                {
                    "name": "Dinner",
                    "items": [
                        "Rajma, extra rice, ghee"
                    ],
                    "calories": 800,
                    "protein_g": 28
                },
            ],
            "hydration_tip": (
                "Add a milk-based shake between meals "
                "for easy extra calories."
            )
        },
    },

    "non_vegetarian": {

        "weight_loss": {
            "calories_total": 1800,
            "meals": [
                {
                    "name": "Breakfast",
                    "items": [
                        "3-egg white omelette with vegetables"
                    ],
                    "calories": 260,
                    "protein_g": 24
                },
                {
                    "name": "Lunch",
                    "items": [
                        "Grilled chicken breast salad"
                    ],
                    "calories": 500,
                    "protein_g": 42
                },
                {
                    "name": "Snack",
                    "items": [
                        "Greek yogurt"
                    ],
                    "calories": 150,
                    "protein_g": 15
                },
                {
                    "name": "Dinner",
                    "items": [
                        "Baked fish, steamed vegetables"
                    ],
                    "calories": 590,
                    "protein_g": 40
                },
            ],
            "hydration_tip": (
                "Lean protein needs water to digest well — "
                "keep sipping through the day."
            )
        },

        "maintenance": {
            "calories_total": 2200,
            "meals": [
                {
                    "name": "Breakfast",
                    "items": [
                        "3-egg omelette with spinach",
                        "Whole grain toast"
                    ],
                    "calories": 450,
                    "protein_g": 30
                },
                {
                    "name": "Lunch",
                    "items": [
                        "Grilled chicken breast, quinoa, roasted veggies"
                    ],
                    "calories": 680,
                    "protein_g": 45
                },
                {
                    "name": "Snack",
                    "items": [
                        "Greek yogurt",
                        "Handful of walnuts"
                    ],
                    "calories": 240,
                    "protein_g": 15
                },
                {
                    "name": "Dinner",
                    "items": [
                        "Baked salmon, sweet potato, green beans"
                    ],
                    "calories": 780,
                    "protein_g": 40
                },
            ],
            "hydration_tip": (
                "Drink a glass of water 20-30 minutes "
                "before meals to support digestion."
            )
        },

        "weight_gain": {
            "calories_total": 2800,
            "meals": [
                {
                    "name": "Breakfast",
                    "items": [
                        "4-egg omelette with cheese, toast, avocado"
                    ],
                    "calories": 680,
                    "protein_g": 38
                },
                {
                    "name": "Lunch",
                    "items": [
                        "Chicken & rice bowl, extra portion, olive oil"
                    ],
                    "calories": 850,
                    "protein_g": 50
                },
                {
                    "name": "Snack",
                    "items": [
                        "Peanut butter sandwich, protein shake"
                    ],
                    "calories": 480,
                    "protein_g": 28
                },
                {
                    "name": "Dinner",
                    "items": [
                        "Grilled steak or salmon, large sweet potato"
                    ],
                    "calories": 790,
                    "protein_g": 45
                },
            ],
            "hydration_tip": (
                "Bulking still needs water — "
                "don't cut fluids to save room for food."
            )
        },
    },
}


# ---------------------------------------------------------------------------
# Mock workout
# ---------------------------------------------------------------------------

def build_mock_workout(
    profile: Optional[dict]
) -> str:

    goal = (profile or {}).get(
        "goal",
        "maintenance"
    )

    equipment = (profile or {}).get(
        "equipment",
        "none"
    )

    max_rank = EQUIPMENT_RANK.get(
        equipment,
        0
    )

    matches = [
        ex
        for ex in EXERCISE_LIBRARY
        if (
            goal in ex["goals"]
            and EQUIPMENT_RANK[ex["equipment"]] <= max_rank
        )
    ]

    if not matches:
        matches = [
            ex
            for ex in EXERCISE_LIBRARY
            if ex["equipment"] == "none"
        ]

    session = random.sample(
        matches,
        k=min(4, len(matches))
    )

    openings = [
        "Here's a fresh session built around your goal and equipment:\n",
        "Try this balanced workout today:\n",
        "Let's make today's training count with this session:\n",
    ]

    lines = [random.choice(openings)]

    for ex in session:
        lines.append(
            f"- **{ex['name']}** — "
            f"{ex['sets']} x {ex['reps']}\n"
            f"  _Form cue: {ex['form_tip']}_"
        )

    lines.append(
        f"\n{random.choice(MOTIVATION_LINES)}"
    )

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Meal prep
# ---------------------------------------------------------------------------

MEAL_PREP_KEYWORDS = (
    "meal prep",
    "meal-prep",
    "meal plan",
    "mealplan",
    "prep meals",
    "food prep",
    "meal ideas",
    "what should i eat",
    "nutrition",
)


MEAL_PREP_FOLLOW_UP_KEYWORDS = (
    "grocery",
    "shopping list",
    "3-day",
    "3 day",
    "three day",
    "three-day",
    "batch cook",
)


ACKNOWLEDGEMENT_WORDS = {
    "sure",
    "yes",
    "yeah",
    "yep",
    "okay",
    "ok",
    "please",
    "go ahead"
}


def get_mock_meal_plan(
    diet: str,
    goal: str
) -> dict:

    diet_plans = MEAL_DATASET.get(
        diet,
        MEAL_DATASET["vegetarian"]
    )

    return diet_plans.get(
        goal,
        diet_plans["maintenance"]
    )


def build_mock_meal_prep(
    profile: Optional[dict]
) -> str:

    diet = (profile or {}).get(
        "diet",
        "vegetarian"
    )

    goal = (profile or {}).get(
        "goal",
        "maintenance"
    )

    plan = get_mock_meal_plan(
        diet,
        goal
    )

    meals = plan["meals"]

    prep_strategies = [
        (
            "Cook two portions of lunch and dinner "
            "so tomorrow is already covered."
        ),
        (
            "Batch the protein, vegetables, and carb separately; "
            "mix them into meals when ready to eat."
        ),
        (
            "Prep three days at once and freeze the last day's "
            "cooked portion for freshness."
        ),
    ]

    shopping_bases = {
        "vegan": (
            "oats, fruit, legumes, tofu or tempeh, "
            "vegetables, and brown rice or quinoa"
        ),
        "vegetarian": (
            "eggs or dairy, lentils or beans, vegetables, "
            "fruit, and whole grains"
        ),
        "non_vegetarian": (
            "eggs, lean chicken or fish, vegetables, "
            "fruit, and rice or potatoes"
        ),
    }

    meal_lines = [
        (
            f"- **{meal['name']}**: "
            f"{', '.join(meal['items'])} "
            f"({meal['calories']} kcal, "
            f"{meal['protein_g']}g protein)"
        )
        for meal in meals
    ]

    return "\n".join([
        (
            f"Here is a simple "
            f"{diet.replace('_', ' ')} meal-prep day "
            f"for {goal.replace('_', ' ')} "
            f"(about {plan['calories_total']} kcal):\n"
        ),
        *meal_lines,
        (
            f"\n**Prep once:** Shop for "
            f"{shopping_bases[diet]}. "
            f"{random.choice(prep_strategies)}"
        ),
        (
            f"**Hydration:** "
            f"{plan['hydration_tip']}"
        ),
        "Want a grocery list or a 3-day version?",
    ])


def build_mock_meal_prep_follow_up(
    profile: Optional[dict]
) -> str:

    diet = (profile or {}).get(
        "diet",
        "vegetarian"
    )

    goal = (profile or {}).get(
        "goal",
        "maintenance"
    )

    plan = get_mock_meal_plan(
        diet,
        goal
    )

    grocery_items = {

        "vegan": [
            "oats and plant milk",
            "berries and bananas",
            "chickpeas or lentils",
            "tofu or tempeh",
            "mixed vegetables",
            "brown rice or quinoa"
        ],

        "vegetarian": [
            "eggs or Greek yogurt",
            "paneer or cottage cheese",
            "lentils or kidney beans",
            "leafy greens and mixed vegetables",
            "fruit",
            "brown rice or whole-grain bread"
        ],

        "non_vegetarian": [
            "eggs",
            "chicken, fish, or lean beef",
            "Greek yogurt",
            "mixed vegetables",
            "fruit",
            "rice, potatoes, or whole-grain bread"
        ],
    }

    meal_names = ", ".join(
        meal["name"].lower()
        for meal in plan["meals"]
    )

    return "\n".join([
        (
            f"Absolutely — here is a **3-day "
            f"{diet.replace('_', ' ')} meal-prep plan** "
            f"for {goal.replace('_', ' ')}."
        ),

        "\n**Grocery list:**",

        *[
            f"- {item}"
            for item in grocery_items[diet]
        ],

        (
            f"\n**Batch-cook plan:** "
            f"Make three servings each of {meal_names}. "
            f"Store days 1–2 in the fridge and freeze day 3. "
            f"Reheat only the meals you will eat that day."
        ),

        (
            f"This keeps you close to "
            f"{plan['calories_total']} kcal per day "
            f"without needing to cook from scratch every time."
        ),
    ])


# ---------------------------------------------------------------------------
# Weekly meal prep
# ---------------------------------------------------------------------------

def build_mock_weekly_meal_prep(
    profile: Optional[dict],
    request_text: str
) -> str:

    goal = (profile or {}).get(
        "goal",
        "maintenance"
    )

    requested_veg_days = re.search(
        r"\b([1-7])\s*days?\b.{0,25}\bveg",
        request_text
    )

    vegetarian_days = (
        int(requested_veg_days.group(1))
        if requested_veg_days
        else 4
    )

    non_vegetarian_days = 7 - vegetarian_days

    vegetarian_target = get_mock_meal_plan(
        "vegetarian",
        goal
    )["calories_total"]

    non_vegetarian_target = get_mock_meal_plan(
        "non_vegetarian",
        goal
    )["calories_total"]

    vegetarian_days_menu = [

        (
            "Day 1",
            "Greek yogurt oats",
            "Paneer and vegetable rice bowl",
            "Lentil dal with spinach"
        ),

        (
            "Day 2",
            "Egg bhurji with whole-grain toast",
            "Rajma quinoa bowl",
            "Tofu or paneer stir-fry"
        ),

        (
            "Day 3",
            "Overnight oats with fruit",
            "Chickpea and paneer wrap",
            "Mixed-vegetable khichdi with curd"
        ),

        (
            "Day 4",
            "Vegetable omelette",
            "Lentil salad with roasted sweet potato",
            "Palak paneer with brown rice"
        ),

        (
            "Day 5",
            "Cottage cheese and fruit",
            "Vegetable pulao with raita",
            "Bean chilli with whole-grain toast"
        ),

        (
            "Day 6",
            "Protein oats",
            "Paneer tikka bowl",
            "Dal, rice, and roasted vegetables"
        ),

        (
            "Day 7",
            "Yogurt, granola, and berries",
            "Egg and vegetable wrap",
            "Chickpea curry with quinoa"
        ),
    ]

    non_vegetarian_days_menu = [

        (
            "Day 1",
            "Egg omelette with toast",
            "Chicken and rice bowl",
            "Baked fish with sweet potato"
        ),

        (
            "Day 2",
            "Greek yogurt with fruit",
            "Chicken salad wrap",
            "Chicken curry with rice and vegetables"
        ),

        (
            "Day 3",
            "Egg bhurji with toast",
            "Tuna or chicken quinoa bowl",
            "Grilled salmon with vegetables"
        ),

        (
            "Day 4",
            "Protein smoothie and eggs",
            "Turkey or chicken sandwich",
            "Lean beef or chicken stir-fry"
        ),

        (
            "Day 5",
            "Overnight oats and yogurt",
            "Chicken burrito bowl",
            "Fish curry with rice"
        ),

        (
            "Day 6",
            "Vegetable omelette",
            "Grilled chicken and potatoes",
            "Chicken pasta with vegetables"
        ),

        (
            "Day 7",
            "Eggs with avocado toast",
            "Chicken wrap",
            "Baked fish with quinoa"
        ),
    ]

    menu_lines = []

    for index in range(vegetarian_days):

        day, breakfast, lunch, dinner = (
            vegetarian_days_menu[index]
        )

        menu_lines.append(
            f"- **{day} — Vegetarian:** "
            f"{breakfast}; {lunch}; {dinner}."
        )

    for index in range(non_vegetarian_days):

        day, breakfast, lunch, dinner = (
            non_vegetarian_days_menu[index]
        )

        day_number = vegetarian_days + index + 1

        menu_lines.append(
            f"- **Day {day_number} — Non-vegetarian:** "
            f"{breakfast}; {lunch}; {dinner}."
        )

    return "\n".join([
        (
            f"Here is your **7-day mixed meal-prep plan**: "
            f"{vegetarian_days} vegetarian days and "
            f"{non_vegetarian_days} non-vegetarian days."
        ),

        "\n".join(menu_lines),

        (
            f"\n**Portions:** Build vegetarian days around "
            f"roughly {vegetarian_target} kcal and "
            f"non-vegetarian days around roughly "
            f"{non_vegetarian_target} kcal for your "
            f"{goal.replace('_', ' ')} goal."
        ),

        (
            "**Prep on one day:** Cook rice/quinoa, "
            "roast vegetables, and make two sauces in bulk. "
            "Keep vegetarian and meat proteins in separate "
            "labelled containers; freeze meals for the final "
            "2–3 days."
        ),

        "Add fruit, yogurt/curd, or nuts as snacks when needed.",
    ])


# ---------------------------------------------------------------------------
# Mock chat
# ---------------------------------------------------------------------------

def mock_chat_stream(
    profile: Optional[dict],
    chat_messages: list[dict]
):

    last_user_text = ""

    for message in reversed(chat_messages):

        if message["role"] == "user":

            last_user_text = (
                message["content"].lower()
            )

            break

    last_assistant_text = ""

    for message in reversed(chat_messages[:-1]):

        if message["role"] == "assistant":

            last_assistant_text = (
                message["content"].lower()
            )

            break

    is_meal_prep_follow_up = (

        any(
            keyword in last_user_text
            for keyword in MEAL_PREP_FOLLOW_UP_KEYWORDS
        )

        or (

            last_user_text.strip(" !.,?")
            in ACKNOWLEDGEMENT_WORDS

            and "meal-prep" in last_assistant_text
        )
    )

    is_weekly_meal_prep = (

        any(
            keyword in last_user_text
            for keyword in MEAL_PREP_KEYWORDS
        )

        and any(
            keyword in last_user_text
            for keyword in (
                "week",
                "weekly",
                "7 day",
                "7-day"
            )
        )
    )

    if is_weekly_meal_prep:

        reply = build_mock_weekly_meal_prep(
            profile,
            last_user_text
        )

    elif is_meal_prep_follow_up:

        reply = build_mock_meal_prep_follow_up(
            profile
        )

    elif any(
        keyword in last_user_text
        for keyword in MEAL_PREP_KEYWORDS
    ):

        reply = build_mock_meal_prep(
            profile
        )

    elif any(
        word in last_user_text
        for word in [
            "motivat",
            "tired",
            "lazy",
            "don't feel",
            "skip"
        ]
    ):

        reply = random.choice(
            MOTIVATION_LINES
        )

    elif any(
        word in last_user_text
        for word in [
            "form",
            "technique",
            "how do i do"
        ]
    ):

        ex = random.choice(
            EXERCISE_LIBRARY
        )

        reply = (
            f"Form cue for **{ex['name']}**: "
            f"{ex['form_tip']} "
            f"Aim for {ex['sets']} sets of {ex['reps']}."
        )

    else:

        reply = build_mock_workout(
            profile
        )

    for word in reply.split(" "):

        yield word + " "

        time.sleep(0.015)


# ---------------------------------------------------------------------------
# Ollama chat
# ---------------------------------------------------------------------------

def ollama_chat_stream(
    system_prompt: str,
    messages: list[dict]
):

    ollama_messages = [
        {
            "role": "system",
            "content": system_prompt
        }
    ] + messages

    with requests.post(
        f"{OLLAMA_HOST}/api/chat",

        json={
            "model": OLLAMA_MODEL,
            "messages": ollama_messages,
            "stream": True
        },

        stream=True,
        timeout=120,
    ) as response:

        response.raise_for_status()

        for line in response.iter_lines():

            if not line:
                continue

            chunk = json.loads(line)

            content = (
                chunk
                .get("message", {})
                .get("content", "")
            )

            if content:
                yield content


# ---------------------------------------------------------------------------
# Groq chat
# ---------------------------------------------------------------------------

def groq_chat_stream(
    system_prompt: str,
    messages: list[dict]
):

    if groq_client is None:

        raise RuntimeError(
            "Groq provider is not configured. "
            "Check GROQ_API_KEY and make sure the groq package is installed."
        )

    groq_messages = [
        {
            "role": "system",
            "content": system_prompt
        }
    ] + messages

    stream = groq_client.chat.completions.create(

        model=GROQ_MODEL,

        messages=groq_messages,

        max_tokens=1024,

        temperature=0.7,

        stream=True,
    )

    for chunk in stream:

        if not chunk.choices:
            continue

        delta = chunk.choices[0].delta

        content = delta.content

        if content:
            yield content


# ---------------------------------------------------------------------------
# Optional Anthropic chat
# ---------------------------------------------------------------------------

def anthropic_chat_stream(
    system_prompt: str,
    messages: list[dict]
):

    if anthropic_client is None:

        raise RuntimeError(
            "Anthropic provider is not configured."
        )

    with anthropic_client.messages.stream(

        model=ANTHROPIC_MODEL,

        max_tokens=1024,

        system=system_prompt,

        messages=messages,

    ) as stream:

        for text in stream.text_stream:

            yield text


# ---------------------------------------------------------------------------
# Meal plan helpers
# ---------------------------------------------------------------------------

def get_ollama_meal_plan(
    prompt: str
) -> dict:

    response = requests.post(

        f"{OLLAMA_HOST}/api/chat",

        json={
            "model": OLLAMA_MODEL,

            "messages": [
                {
                    "role": "user",
                    "content": prompt
                }
            ],

            "stream": False,

            "format": "json"
        },

        timeout=120,
    )

    response.raise_for_status()

    raw_text = response.json()[
        "message"
    ]["content"]

    return json.loads(raw_text)


def get_groq_meal_plan(
    prompt: str
) -> dict:

    if groq_client is None:

        raise RuntimeError(
            "Groq provider is not configured."
        )

    response = groq_client.chat.completions.create(

        model=GROQ_MODEL,

        messages=[
            {
                "role": "user",
                "content": prompt
            }
        ],

        max_tokens=800,

        temperature=0.3,

        response_format={
            "type": "json_object"
        }
    )

    raw_text = response.choices[0].message.content

    return json.loads(raw_text)


def get_anthropic_meal_plan(
    prompt: str
) -> dict:

    if anthropic_client is None:

        raise RuntimeError(
            "Anthropic provider is not configured."
        )

    response = anthropic_client.messages.create(

        model=ANTHROPIC_MODEL,

        max_tokens=800,

        messages=[
            {
                "role": "user",
                "content": prompt
            }
        ],
    )

    return json.loads(
        response.content[0].text
    )


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.get("/api/health")
def health():

    return {
        "status": "ok",
        "llm_provider": LLM_PROVIDER
    }


# ---------------------------------------------------------------------------
# Profile
# ---------------------------------------------------------------------------

@app.post("/api/profile")
def save_profile(
    profile: Profile
):

    PROFILE_STORE[
        profile.session_id
    ] = profile.model_dump()

    return {
        "saved": True,
        "profile": profile
    }


@app.get("/api/profile/{session_id}")
def get_profile(
    session_id: str
):

    profile = PROFILE_STORE.get(
        session_id
    )

    if not profile:

        raise HTTPException(
            status_code=404,
            detail="No profile found for this session"
        )

    return profile


# ---------------------------------------------------------------------------
# Chat
# ---------------------------------------------------------------------------

@app.post("/api/chat")
def chat(
    req: ChatRequest
):

    profile = PROFILE_STORE.get(
        req.session_id
    )

    system_prompt = build_system_prompt(
        profile
    )

    chat_messages = [
        {
            "role": message.role,
            "content": message.content
        }

        for message in req.messages
    ]

    def event_stream():

        try:

            if LLM_PROVIDER == "mock":

                token_source = mock_chat_stream(
                    profile,
                    chat_messages
                )

            elif LLM_PROVIDER == "ollama":

                token_source = ollama_chat_stream(
                    system_prompt,
                    chat_messages
                )

            elif LLM_PROVIDER == "groq":

                token_source = groq_chat_stream(
                    system_prompt,
                    chat_messages
                )

            elif LLM_PROVIDER == "anthropic":

                token_source = anthropic_chat_stream(
                    system_prompt,
                    chat_messages
                )

            else:

                raise RuntimeError(
                    f"Unsupported LLM_PROVIDER: {LLM_PROVIDER}"
                )

            for text in token_source:

                yield (
                    "data: "
                    + json.dumps({
                        "delta": text
                    })
                    + "\n\n"
                )

            yield (
                "data: "
                + json.dumps({
                    "done": True
                })
                + "\n\n"
            )

        except Exception as error:

            yield (
                "data: "
                + json.dumps({
                    "error": str(error)
                })
                + "\n\n"
            )

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream"
    )


# ---------------------------------------------------------------------------
# Meal plan
# ---------------------------------------------------------------------------

@app.post("/api/meal-plan")
def meal_plan(
    req: MealPlanRequest
):

    if LLM_PROVIDER == "mock":

        return get_mock_meal_plan(
            req.diet,
            req.goal
        )

    calorie_line = (

        f"Target roughly {req.calorie_target} calories "
        "for the day."

        if req.calorie_target

        else

        "Choose a sensible calorie target "
        "for the stated goal."
    )

    prompt = f"""
Generate a one-day meal plan as STRICT JSON only.

Do not include markdown.
Do not include prose.
Do not include code fences.

Use exactly this structure:

{{
    "calories_total": number,
    "meals": [
        {{
            "name": "Breakfast",
            "items": ["..."],
            "calories": number,
            "protein_g": number
        }},
        {{
            "name": "Lunch",
            "items": ["..."],
            "calories": number,
            "protein_g": number
        }},
        {{
            "name": "Snack",
            "items": ["..."],
            "calories": number,
            "protein_g": number
        }},
        {{
            "name": "Dinner",
            "items": ["..."],
            "calories": number,
            "protein_g": number
        }}
    ],
    "hydration_tip": "..."
}}

Constraints:

- Diet type: {req.diet.replace('_', ' ')}
- Goal: {req.goal.replace('_', ' ')}
- {calorie_line}
- Use widely available ingredients.
- No brand names.
- Keep the meals practical.
"""

    try:

        if LLM_PROVIDER == "ollama":

            plan = get_ollama_meal_plan(
                prompt
            )

        elif LLM_PROVIDER == "groq":

            plan = get_groq_meal_plan(
                prompt
            )

        elif LLM_PROVIDER == "anthropic":

            plan = get_anthropic_meal_plan(
                prompt
            )

        else:

            raise RuntimeError(
                f"Unsupported LLM_PROVIDER: {LLM_PROVIDER}"
            )

        if isinstance(
            plan.get("meals"),
            list
        ):

            plan["calories_total"] = sum(
                int(
                    meal.get(
                        "calories",
                        0
                    ) or 0
                )

                for meal in plan["meals"]
            )

        return plan

    except json.JSONDecodeError:

        raise HTTPException(
            status_code=502,
            detail=(
                "Model returned non-JSON output; retry"
            )
        )

    except Exception as error:

        raise HTTPException(
            status_code=500,
            detail=str(error)
        )


# ---------------------------------------------------------------------------
# Progress
# ---------------------------------------------------------------------------

@app.post("/api/progress")
def log_progress(
    entry: ProgressEntry
):

    entry_date = (
        entry.entry_date
        or str(date.today())
    )

    session_entries = PROGRESS_STORE.setdefault(
        entry.session_id,
        {}
    )

    session_entries[entry_date] = {

        "goal_percent_complete":
            entry.goal_percent_complete,

        "workout_done":
            entry.workout_done,

        "meal_plan_followed":
            entry.meal_plan_followed,

        "mood_note":
            entry.mood_note,
    }

    return {
        "saved": True,
        "date": entry_date
    }


@app.get("/api/progress/{session_id}")
def get_progress(
    session_id: str
):

    return PROGRESS_STORE.get(
        session_id,
        {}
    )


# ---------------------------------------------------------------------------
# New session
# ---------------------------------------------------------------------------

@app.post("/api/session")
def new_session():

    return {
        "session_id": str(
            uuid.uuid4()
        )
    }


# ---------------------------------------------------------------------------
# Frontend
# ---------------------------------------------------------------------------

STATIC_DIR = os.path.join(
    os.path.dirname(__file__),
    "static"
)


if os.path.isdir(STATIC_DIR):

    app.mount(
        "/",
        StaticFiles(
            directory=STATIC_DIR,
            html=True
        ),
        name="static"
    )