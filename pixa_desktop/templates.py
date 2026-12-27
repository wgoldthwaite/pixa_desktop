"""Inspiration templates, modelled on the example logs Pixa shows."""

TEMPLATES = [
    {"title": "rate my day⭐", "description": "Give every day one to five stars.",
     "keys": [("5 stars", "#7DB87F"), ("4 stars", "#C5E8C7"), ("3 stars", "#FFF6A8"),
              ("2 stars", "#FA9C8A"), ("1 star", "#F5525E")]},
    {"title": "mood😊", "description": "How did today feel?",
     "keys": [("amazing", "#7DB87F"), ("good", "#C5E8C7"), ("okay", "#FFF6A8"),
              ("sad", "#9AD0EC"), ("anxious", "#D7C9F4"), ("angry", "#F5525E")]},
    {"title": "reading log📖", "description": "Did you read today?",
     "keys": [("read today", "#FA9BE6"), ("did not read today", "#FCD9F4")],
     "goals": [{"title": "Read 200 days", "emoji": "📚", "target": 200, "period": "year", "keys": ["read today"]}]},
    {"title": "gym log🏋️", "description": "Track what you trained.",
     "keys": [("upper body", "#B48CC8"), ("lower body", "#8DBA87"), ("cardio", "#8FBCD4")],
     "goals": [{"title": "Gym 100 times", "emoji": "💯", "target": 100, "period": "year",
                "keys": ["upper body", "lower body", "cardio"]}]},
    {"title": "health log🧘", "description": "Notice how your body is doing.",
     "keys": [("well", "#7DB87F"), ("cold", "#F7C6D9"), ("fever", "#FCD9F4"), ("headache", "#FFF6A8"),
              ("stomach pain", "#FA9C8A"), ("body pain", "#FFC48C"), ("nausea", "#FF6F91")]},
    {"title": "period log🩸", "description": "Cycle tracking at a glance.",
     "keys": [("light", "#F7C6D9"), ("medium", "#FF6F91"), ("heavy", "#F5525E"), ("spotting", "#FCD9F4")]},
    {"title": "sleep😴", "description": "How many hours did you get?",
     "keys": [("9h+", "#6FA8DC"), ("8h", "#9AD0EC"), ("7h", "#C3DDF7"), ("6h", "#FFE08A"), ("<6h", "#FA9C8A")]},
    {"title": "water💧", "description": "Did you drink enough?",
     "keys": [("8 glasses", "#6FA8DC"), ("4-7 glasses", "#C3DDF7"), ("too little", "#FFE08A")]},
    {"title": "anxiety🌧️", "description": "Spot the calm and the stormy days.",
     "keys": [("calm", "#B5EAD7"), ("a little", "#FFF6A8"), ("anxious", "#FFC48C"), ("very anxious", "#F5525E")]},
    {"title": "running🏃", "description": "Distance or effort per day.",
     "keys": [("long run", "#7DB87F"), ("easy run", "#C5E8C7"), ("intervals", "#FFC48C"), ("rest", "#E0E0E0")],
     "goals": [{"title": "Run 3 times a week", "emoji": "🏃", "target": 3, "period": "week",
                "keys": ["long run", "easy run", "intervals"]}]},
    {"title": "no spend💸", "description": "Keep your spending honest.",
     "keys": [("no spend", "#7DB87F"), ("necessary", "#FFF6A8"), ("treat", "#FA9C8A")]},
    {"title": "meditation🪷", "description": "Minutes of stillness.",
     "keys": [("20 min+", "#B48CC8"), ("10 min", "#D7C9F4"), ("5 min", "#F0E6FF")]},
]


def template_keys(t):
    return [{"name": n, "color": c} for n, c in t["keys"]]
