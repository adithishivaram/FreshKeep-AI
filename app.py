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

    # MEALS TABLE
    c.execute("""
        CREATE TABLE IF NOT EXISTS meals
        (id INTEGER PRIMARY KEY, day TEXT, food TEXT, portion TEXT,
         calories REAL, protein REAL, carbs REAL, fat REAL)
    """)

    meal_columns = [
        row[1] for row in c.execute("PRAGMA table_info(meals)").fetchall()
    ]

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

    # HEALTH TABLE
    c.execute("""
        CREATE TABLE IF NOT EXISTS health
        (id INTEGER PRIMARY KEY, day TEXT, weight REAL, water REAL,
         activity TEXT, notes TEXT)
    """)

    health_columns = [
        row[1] for row in c.execute("PRAGMA table_info(health)").fetchall()
    ]

    required_health_columns = {
        "day": "TEXT",
        "weight": "REAL DEFAULT 0",
        "water": "REAL DEFAULT 0",
        "activity": "TEXT DEFAULT ''",
        "notes": "TEXT DEFAULT ''",
    }

    for column, data_type in required_health_columns.items():
        if column not in health_columns:
            c.execute(f"ALTER TABLE health ADD COLUMN {column} {data_type}")

    # INVENTORY TABLE
    c.execute("""
        CREATE TABLE IF NOT EXISTS inventory
        (id INTEGER PRIMARY KEY, food TEXT, quantity TEXT, expiry TEXT)
    """)

    inventory_columns = [
        row[1] for row in c.execute("PRAGMA table_info(inventory)").fetchall()
    ]

    required_inventory_columns = {
        "food": "TEXT",
        "quantity": "TEXT DEFAULT ''",
        "expiry": "TEXT",
    }

    for column, data_type in required_inventory_columns.items():
        if column not in inventory_columns:
            c.execute(f"ALTER TABLE inventory ADD COLUMN {column} {data_type}")

    # GOALS TABLE
    c.execute("""
        CREATE TABLE IF NOT EXISTS goals
        (id INTEGER PRIMARY KEY, calories REAL DEFAULT 2000,
         protein REAL DEFAULT 60)
    """)

    goal_columns = [
        row[1] for row in c.execute("PRAGMA table_info(goals)").fetchall()
    ]

    if "calories" not in goal_columns:
        c.execute("ALTER TABLE goals ADD COLUMN calories REAL DEFAULT 2000")

    if "protein" not in goal_columns:
        c.execute("ALTER TABLE goals ADD COLUMN protein REAL DEFAULT 60")

    count = c.execute("SELECT count(*) FROM goals").fetchone()[0]

    if count == 0:
        c.execute("INSERT INTO goals(calories, protein) VALUES(2000, 60)")

    c.commit()
    return c


db = conn()


def get_key():
    try:
        return st.secrets["GEMINI_API_KEY"]
    except Exception:
        return os.getenv("GEMINI_API_KEY", "")


def estimate_image(image, portion):
    key = get_key()

    if not key:
        st.error(
            "Gemini API key missing. Add GEMINI_API_KEY in "
            "Streamlit Cloud → Settings → Secrets."
        )
        return None

    client = genai.Client(api_key=key)

    prompt = f"""
You are a food recognition and nutrition estimation assistant focused on Indian cuisine.
Analyze the image and identify the most likely food or foods (Indian foods across regions:
South Indian, North Indian, East Indian, West Indian, snacks, sweets, beverages, thalis).
Portion provided by user: {portion}.
Estimate nutrition for this portion. Do not claim exactness; values are approximate.
If image is unclear, state that and give a low-confidence identification.
Return ONLY valid JSON with keys:
food_name (string), confidence (string: High/Medium/Low),
portion (string), calories_kcal (number), protein_g (number),
carbs_g (number), fat_g (number), ingredients (array of strings),
description (string), estimation_note (string).
"""

    try:
        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=[
                prompt,
                types.Part.from_bytes(data=image, mime_type="image/jpeg")
            ],
            config=types.GenerateContentConfig(temperature=0.2)
        )

        raw = response.text.strip()
        raw = raw.removeprefix("```json").removesuffix("```").strip()

        return json.loads(raw)

    except Exception as e:
        st.error(f"Image analysis failed: {e}")
        return None


tabs = st.tabs([
    "📸 Food Image AI",
    "🍽️ Nutrition Tracker",
    "💧 Health Records",
    "🥫 Food Inventory",
    "📊 Weekly Analytics",
    "🍲 Meal Ideas",
    "💬 FreshKeep Chat",
    "🎯 Goals"
])


# FOOD IMAGE AI
with tabs[0]:
    st.subheader("AI Indian Food Recognition")

    st.write(
        "Upload a meal photo. Gemini vision attempts to recognize "
        "the food and estimate nutrition."
    )

    uploaded = st.file_uploader(
        "Upload food image",
        type=["jpg", "jpeg", "png", "webp"]
    )

    portion = st.selectbox(
        "Approximate portion",
        [
            "1 serving / plate",
            "Small serving",
            "Large serving",
            "2 servings",
            "Custom portion"
        ]
    )

    custom = st.text_input(
        "Describe custom portion (optional)",
        placeholder="e.g. 2 medium dosas and 1 small bowl sambar"
    )

    portion_text = custom if portion == "Custom portion" and custom else portion

    if uploaded:
        image = Image.open(uploaded).convert("RGB")

        st.image(
            image,
            caption="Uploaded food photo",
            use_container_width=True
        )

        if st.button(
            "✨ Identify food & estimate nutrition",
            type="primary"
        ):
            with st.spinner("Analyzing image…"):
                buf = io.BytesIO()
                image.save(buf, format="JPEG", quality=90)

                result = estimate_image(buf.getvalue(), portion_text)

            if result:
                st.session_state["food_ai_result"] = result

    result = st.session_state.get("food_ai_result")

    if result:
        st.markdown(f"### {result.get('food_name', 'Identified food')}")

        st.caption(
            f"Confidence: {result.get('confidence', 'Unspecified')} "
            f"• Portion: {result.get('portion', portion_text)}"
        )

        cols = st.columns(4)

        for col, label, key, unit in zip(
            cols,
            ["Calories", "Protein", "Carbs", "Fat"],
            ["calories_kcal", "protein_g", "carbs_g", "fat_g"],
            ["kcal", "g", "g", "g"]
        ):
            col.metric(label, f"{result.get(key, 0)} {unit}")

        st.write(
            "**Likely ingredients:**",
            ", ".join(result.get("ingredients", []))
        )

        st.write(result.get("description", ""))

        st.info(
            result.get(
                "estimation_note",
                "Nutrition is approximate; recipe and oil quantity affect values."
            )
        )

        if st.button("➕ Add recognized food to today's tracker"):
            db.execute(
                """
                INSERT INTO meals
                (day, food, portion, calories, protein, carbs, fat)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    date.today().isoformat(),
                    result.get("food_name", "Food"),
                    result.get("portion", portion_text),
                    float(result.get("calories_kcal", 0)),
                    float(result.get("protein_g", 0)),
                    float(result.get("carbs_g", 0)),
                    float(result.get("fat_g", 0))
                )
            )

            db.commit()
            st.success("Added to today's nutrition tracker!")


# NUTRITION TRACKER
with tabs[1]:
    st.subheader("Log a meal")

    with st.form("meal_form"):
        food = st.text_input("Food name", placeholder="e.g. Masala dosa")
        serving = st.text_input("Portion", "1 serving")

        c1, c2, c3, c4 = st.columns(4)

        kcal = c1.number_input("Calories (kcal)", min_value=0.0, value=300.0)
        protein = c2.number_input("Protein (g)", min_value=0.0, value=8.0)
        carbs = c3.number_input("Carbs (g)", min_value=0.0, value=45.0)
        fat = c4.number_input("Fat (g)", min_value=0.0, value=10.0)

        if st.form_submit_button("Save meal"):
            if food.strip():
                db.execute(
                    """
                    INSERT INTO meals
                    (day, food, portion, calories, protein, carbs, fat)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        date.today().isoformat(),
                        food,
                        serving,
                        kcal,
                        protein,
                        carbs,
                        fat
                    )
                )

                db.commit()
                st.success("Meal saved.")

    meals = pd.read_sql_query(
        "SELECT * FROM meals WHERE day=? ORDER BY id DESC",
        db,
        params=(date.today().isoformat(),)
    )

    if not meals.empty:
        st.dataframe(meals.drop(columns=["id"]), use_container_width=True)

        st.write("**Today's totals**")

        nutrition_cols = ["calories", "protein", "carbs", "fat"]

        for col in nutrition_cols:
            if col not in meals.columns:
                meals[col] = 0

        for col in nutrition_cols:
            meals[col] = pd.to_numeric(
                meals[col],
                errors="coerce"
            ).fillna(0)

        metrics = meals[nutrition_cols].sum()

        c1, c2, c3, c4 = st.columns(4)

        c1.metric("Calories", f"{metrics.calories:.0f} kcal")
        c2.metric("Protein", f"{metrics.protein:.1f} g")
        c3.metric("Carbs", f"{metrics.carbs:.1f} g")
        c4.metric("Fat", f"{metrics.fat:.1f} g")

        if st.button("Delete today's meal entries"):
            db.execute(
                "DELETE FROM meals WHERE day=?",
                (date.today().isoformat(),)
            )

            db.commit()
            st.rerun()

    else:
        st.info("No meals logged today yet.")


# HEALTH RECORDS
with tabs[2]:
    st.subheader("Daily health records")

    with st.form("health_form"):
        weight = st.number_input("Weight (kg)", min_value=0.0, value=60.0)
        water = st.number_input("Water intake (litres)", min_value=0.0, value=2.0)

        activity = st.selectbox(
            "Activity",
            ["Sedentary", "Light", "Moderate", "Active", "Very active"]
        )

        notes = st.text_area("Notes")

        if st.form_submit_button("Save health record"):
            db.execute(
                """
                INSERT INTO health(day, weight, water, activity, notes)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    date.today().isoformat(),
                    weight,
                    water,
                    activity,
                    notes
                )
            )

            db.commit()
            st.success("Record saved.")

    h = pd.read_sql_query(
        """
        SELECT day, weight, water, activity, notes
        FROM health
        ORDER BY day DESC
        LIMIT 30
        """,
        db
    )

    st.dataframe(h, use_container_width=True)


# FOOD INVENTORY
with tabs[3]:
    st.subheader("Food inventory & expiry alerts")

    with st.form("inventory_form"):
        item = st.text_input("Food item", placeholder="e.g. Milk, tomatoes, rice")
        quantity = st.text_input("Quantity", "1 pack")

        expiry = st.date_input(
            "Expiry date",
            value=date.today() + timedelta(days=3)
        )

        if st.form_submit_button("Add inventory item"):
            if item.strip():
                db.execute(
                    "INSERT INTO inventory(food, quantity, expiry) VALUES (?, ?, ?)",
                    (item, quantity, expiry.isoformat())
                )

                db.commit()
                st.success("Inventory item added.")

    inv = pd.read_sql_query(
        "SELECT * FROM inventory ORDER BY expiry",
        db
    )

    if not inv.empty:
        for _, row in inv.iterrows():
            days = (
                date.fromisoformat(row["expiry"]) - date.today()
            ).days

            status = (
                "⛔ Expired"
                if days < 0
                else "🔴 Expires today"
                if days == 0
                else "🟠 Expires soon"
                if days <= 3
                else "🟢 Fresh"
            )

            st.write(
                f"**{row['food']}** — {row['quantity']} "
                f"• expiry {row['expiry']} • {status}"
            )

        st.dataframe(inv.drop(columns=["id"]), use_container_width=True)

        item_to_delete = st.selectbox(
            "Remove item",
            inv["id"].tolist(),
            format_func=lambda x: inv.loc[
                inv.id == x, "food"
            ].iloc[0]
        )

        if st.button("Remove selected inventory item"):
            db.execute(
                "DELETE FROM inventory WHERE id=?",
                (int(item_to_delete),)
            )

            db.commit()
            st.rerun()

    else:
        st.info("Inventory is empty.")


# WEEKLY ANALYTICS
with tabs[4]:
    st.subheader("Weekly nutrition analytics")

    start = (date.today() - timedelta(days=6)).isoformat()

    weekly = pd.read_sql_query(
        """
        SELECT day,
               SUM(calories) calories,
               SUM(protein) protein
        FROM meals
        WHERE day >= ?
        GROUP BY day
        ORDER BY day
        """,
        db,
        params=(start,)
    )

    if not weekly.empty:
        st.line_chart(
            weekly.set_index("day")[["calories", "protein"]]
        )

        st.dataframe(weekly, use_container_width=True)

    else:
        st.info("Log meals to see your charts.")


# MEAL IDEAS
with tabs[5]:
    st.subheader("Meal ideas from your inventory")

    inventory_names = db.execute("SELECT food FROM inventory").fetchall()
    items = [r[0] for r in inventory_names]

    st.write(
        "Available ingredients:",
        ", ".join(items) if items else "No items added yet."
    )

    if st.button("Suggest Indian meal ideas"):
        if items:
            prompt = (
                "Suggest 5 practical Indian meal ideas using some of these "
                "ingredients: "
                + ", ".join(items)
                + ". Include brief preparation ideas and avoid claiming exact nutrition."
            )

            key = get_key()

            if key:
                try:
                    with st.spinner("Generating meal suggestions..."):
                        try:
    key = get_key()

    if not key:
        st.error("Gemini API key is missing.")
    else:
        with st.spinner("FreshKeep AI is thinking..."):
            client = genai.Client(api_key=key)

            response = client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=user_message
            )

            st.write(response.text)

except Exception as e:
    st.error(f"Chat error: {e}")

                        answer = client.models.generate_content(
                            model="gemini-3.5-flash-lite",
                            contents=prompt
                        )

                    if answer.text:
                        st.markdown("### 🍲 Suggested Indian Meals")
                        st.markdown(answer.text)
                    else:
                        st.warning("Gemini returned an empty response.")

                except Exception as e:
                    st.error(f"Could not generate suggestions: {e}")

            else:
                st.info("Add Gemini API key to enable AI meal suggestions.")

        else:
            st.info("Add food items to inventory first.")


# FRESHKEEP CHAT
with tabs[6]:
    st.subheader("Ask FreshKeep")

    st.caption(
        "Chat answers are AI-generated and can be approximate. "
        "Don't use for medical advice."
    )

    question = st.text_input(
        "Ask about Indian food nutrition, meals, or reducing food waste"
    )

    if st.button("Ask FreshKeep"):
        if question and get_key():
            try:
                prompt = """You are FreshKeep AI, a helpful assistant for Indian cuisine, everyday nutrition,
food storage, expiry awareness and food waste reduction. Give concise, practical answers.
Nutrition estimates are approximate; don't diagnose or replace professional medical advice.
User question: """ + question

                response = genai.Client(
                    api_key=get_key()
                ).models.generate_content(
                    model="gemini-3.5-flash-lite",
                    contents=prompt
                )

                st.markdown(response.text)

            except Exception as e:
                st.error(f"Chat error: {e}")

        elif not get_key():
            st.error("Gemini API key is not configured.")

        else:
            st.warning("Please type a question.")


# GOALS
with tabs[7]:
    st.subheader("Personal nutrition goals")

    goals = db.execute(
        "SELECT calories, protein FROM goals LIMIT 1"
    ).fetchone()

    if goals is None:
        db.execute(
            "INSERT INTO goals (calories, protein) VALUES (?, ?)",
            (2000, 60)
        )
        db.commit()
        goals = (2000, 60)

    # GOAL INPUT FORM
    with st.form("goal_form"):
        goal_cal = st.number_input(
            "Daily calorie goal (kcal)",
            min_value=500.0,
            value=float(goals[0])
        )

        goal_pro = st.number_input(
            "Daily protein goal (g)",
            min_value=10.0,
            value=float(goals[1])
        )

        if st.form_submit_button("Update goals"):
            db.execute(
                "UPDATE goals SET calories=?, protein=?",
                (goal_cal, goal_pro)
            )
            db.commit()
            st.success("Goals updated.")

    # TODAY'S PROGRESS
    today = db.execute(
        """
        SELECT COALESCE(SUM(calories), 0),
               COALESCE(SUM(protein), 0)
        FROM meals
        WHERE day=?
        """,
        (date.today().isoformat(),)
    ).fetchone()

    st.metric(
        "Calories progress",
        f"{today[0]:.0f} / {goal_cal} kcal"
    )

    st.progress(
        min(1.0, today[0] / goal_cal) if goal_cal else 0
    )

    st.metric(
        "Protein progress",
        f"{today[1]:.1f} / {goal_pro} g"
    )

    st.progress(
        min(1.0, today[1] / goal_pro) if goal_pro else 0
    )


st.divider()

st.caption(
    "FreshKeep AI is an educational prototype. Image recognition and "
    "nutrition values can be wrong; verify food and portions. "
    "It is not medical advice."
)
