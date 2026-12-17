import streamlit as st
import sqlite3
import pandas as pd
from datetime import date, datetime, timedelta
from PIL import Image
import io, json, os
from google import genai
from google.genai import types

st.set_page_config(page_title="FreshKeep AI", page_icon="🥗", layout="wide")
st.title("🥗 FreshKeep AI")
st.caption("Indian food nutrition • daily health tracking • food expiry prevention")

DB = "freshkeep.db"
def conn():
    c = sqlite3.connect(DB, check_same_thread=False)

    c.execute("""
        CREATE TABLE IF NOT EXISTS meals
        (id INTEGER PRIMARY KEY, day TEXT, food TEXT, portion TEXT,
         calories REAL, protein REAL, carbs REAL, fat REAL)
    """)

    # Migrate older meals tables to include all nutrition columns
    meal_columns = [row[1] for row in c.execute("PRAGMA table_info(meals)").fetchall()]
    required_meal_columns = {
        "day": "TEXT",
        "food": "TEXT",
        "portion": "TEXT",
        "calories": "REAL DEFAULT 0",
        "protein": "REAL DEFAULT 0",
        "carbs": "REAL DEFAULT 0",
        "fat": "REAL DEFAULT 0",
    }
    for column, data_type in required_meal_columns.items():
        if column not in meal_columns:
            c.execute(f"ALTER TABLE meals ADD COLUMN {column} {data_type}")
