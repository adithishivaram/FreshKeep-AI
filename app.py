import streamlit as st
import sqlite3
import pandas as pd
from datetime import date, datetime, timedelta
from PIL import Image
import io, json, os, hashlib, hmac, secrets
from google import genai
from google.genai import types

st.set_page_config(page_title="FreshKeep AI", page_icon="🥗", layout="wide")
st.title("🥗 FreshKeep AI")
st.caption("Indian food nutrition • daily health tracking • food expiry prevention")

DB = "freshkeep.db"


def conn():
    c = sqlite3.connect(DB, check_same_thread=False)

    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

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

    meals_columns = [row[1] for row in c.execute("PRAGMA table_info(meals)").fetchall()]
    if "user_id" not in meals_columns:
        c.execute("ALTER TABLE meals ADD COLUMN user_id INTEGER")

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

    health_columns = [row[1] for row in c.execute("PRAGMA table_info(health)").fetchall()]
    if "user_id" not in health_columns:
        c.execute("ALTER TABLE health ADD COLUMN user_id INTEGER")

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

    inventory_columns = [row[1] for row in c.execute("PRAGMA table_info(inventory)").fetchall()]
    if "user_id" not in inventory_columns:
        c.execute("ALTER TABLE inventory ADD COLUMN user_id INTEGER")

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
    if "user_id" not in goal_columns:
        c.execute("ALTER TABLE goals ADD COLUMN user_id INTEGER")

    c.commit()
    return c


db = conn()


def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 200_000).hex()
    return f"{salt}${digest}"


def verify_password(password, stored_hash):
    try:
        salt, expected = stored_hash.split("$", 1)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 200_000).hex()
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def authenticate_user():
    if st.session_state.get("user_id"):
        return

    st.title("🔐 FreshKeep AI — Account")
    signup_tab, login_tab = st.tabs(["Create account", "Login"])

    with signup_tab:
        with st.form("signup_form"):
            new_username = st.text_input("Choose username", max_chars=32)
            new_password = st.text_input("Choose password (min 8 characters)", type="password")
            confirm_password = st.text_input("Confirm password", type="password")
            signup = st.form_submit_button("Create account")

        if signup:
            username = new_username.strip()
            if len(username) < 3 or not username.replace("_", "").isalnum():
                st.error("Username must be 3–32 characters (letters, numbers, underscores).")
            elif len(new_password) < 8:
                st.error("Password must contain at least 8 characters.")
            elif new_password != confirm_password:
                st.error("Passwords do not match.")
            else:
                try:
                    cur = db.execute(
                        "INSERT INTO users(username, password_hash) VALUES (?, ?)",
                        (username, hash_password(new_password))
                    )
                    new_id = cur.lastrowid
                    # First account claims existing unassigned records from the old app.
                    if db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 1:
                        for table in ("meals", "health", "inventory", "goals"):
                            db.execute(f"UPDATE {table} SET user_id=? WHERE user_id IS NULL", (new_id,))
                    db.execute(
                        "INSERT INTO goals(calories, protein, user_id) VALUES (2000, 60, ?)",
                        (new_id,)
                    )
                    db.commit()
                    st.session_state["user_id"] = new_id
                    st.session_state["username"] = username
                    st.success("Account created! Welcome to FreshKeep.")
                    st.rerun()
                except sqlite3.IntegrityError:
                    st.error("That username already exists. Please choose another.")

    with login_tab:
        with st.form("login_form"):
            username = st.text_input("Username", key="login_username")
            password = st.text_input("Password", type="password", key="login_password")
            login = st.form_submit_button("Login")

        if login:
            row = db.execute(
                "SELECT id, username, password_hash FROM users WHERE username=?",
                (username.strip(),)
            ).fetchone()
            if row and verify_password(password, row[2]):
                st.session_state["user_id"] = row[0]
                st.session_state["username"] = row[1]
                st.rerun()
            else:
                st.error("Invalid username or password.")

    st.stop()


authenticate_user()
USER_ID = int(st.session_state["user_id"])
st.sidebar.success(f"Logged in as: {st.session_state.get('username', 'User')}")
if st.sidebar.button("Logout"):
    st.session_state.pop("user_id", None)
    st.session_state.pop("username", None)
    st.rerun()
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
                (day, food, portion, calories, protein, carbs, fat, user_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    date.today().isoformat(),
                    result.get("food_name", "Food"),
                    result.get("portion", portion_text),
                    float(result.get("calories_kcal", 0)),
                    float(result.get("protein_g", 0)),
                    float(result.get("carbs_g", 0)),
                    float(result.get("fat_g", 0)),
                    USER_ID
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
                    (day, food, portion, calories, protein, carbs, fat, user_id)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        date.today().isoformat(),
                        food,
                        serving,
                        kcal,
                        protein,
                        carbs,
                        fat,
                        USER_ID
                    )
                )

                db.commit()
                st.success("Meal saved.")

    meals = pd.read_sql_query(
        "SELECT * FROM meals WHERE day=? AND user_id=? ORDER BY id DESC",
        db,
        params=(date.today().isoformat(), USER_ID)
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
                "DELETE FROM meals WHERE day=? AND user_id=?",
                (date.today().isoformat(), USER_ID)
            )

            db.commit()
            st.rerun()

    else:
        st.info("No meals logged today yet.")
        # HEALTH RECORDS
with tabs[2]:
    st.subheader("Daily Health Records")

    with st.form("health_form"):
        health_day = st.date_input("Date", value=date.today())
        weight = st.number_input("Weight (kg)", min_value=0.0, value=60.0)
        water = st.number_input("Water intake (litres)", min_value=0.0, value=2.0)
        activity = st.selectbox(
            "Activity",
            ["Sedentary", "Light", "Moderate", "Active", "Very Active"]
        )
        notes = st.text_area("Notes")

        if st.form_submit_button("Save health record"):
            db.execute(
                """
                INSERT INTO health
                (day, weight, water, activity, notes, user_id)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    health_day.isoformat(),
                    weight,
                    water,
                    activity,
                    notes,
                    USER_ID
                )
            )
            db.commit()
            st.success("Health record saved.")

    h = pd.read_sql_query(
        """
        SELECT rowid AS record_id, day, weight, water, activity, notes
        FROM health
        WHERE user_id=?
        ORDER BY day DESC, rowid DESC
        LIMIT 30
        """,
        db,
        params=(USER_ID,)
    )

    if not h.empty:
        st.subheader("Recent health records")
        st.dataframe(
            h.drop(columns=["record_id"]),
            use_container_width=True
        )

        selected_record = st.selectbox(
            "Select record to delete",
            h["record_id"].tolist(),
            format_func=lambda x: (
                f"Record {x} — "
                f"{h.loc[h['record_id'] == x, 'day'].iloc[0]}"
            )
        )

        if st.button("Delete selected health record"):
            db.execute(
                "DELETE FROM health WHERE rowid=? AND user_id=?",
                (selected_record, USER_ID)
            )
            db.commit()
            st.success("Health record deleted.")
            st.rerun()

        if st.button("Clear all my health records"):
            db.execute(
                "DELETE FROM health WHERE user_id=?",
                (USER_ID,)
            )
            db.commit()
            st.success("Your health records cleared.")
            st.rerun()
    else:
        st.info("No health records saved yet.")


# FOOD INVENTORY
with tabs[3]:
    st.subheader("Food Inventory")

    with st.form("inventory_form"):
        inventory_food = st.text_input(
            "Food item",
            placeholder="e.g. Milk"
        )
        quantity = st.text_input(
            "Quantity",
            placeholder="e.g. 1 litre"
        )
        expiry = st.date_input(
            "Expiry date",
            value=date.today() + timedelta(days=3)
        )

        if st.form_submit_button("Add food item"):
            if inventory_food.strip():
                db.execute(
                    """
                    INSERT INTO inventory
                    (food, quantity, expiry, user_id)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        inventory_food.strip(),
                        quantity.strip(),
                        expiry.isoformat(),
                        USER_ID
                    )
                )
                db.commit()
                st.success("Food item added.")
                st.rerun()

    inventory = pd.read_sql_query(
        """
        SELECT id, food, quantity, expiry
        FROM inventory
        WHERE user_id=?
        ORDER BY expiry ASC
        """,
        db,
        params=(USER_ID,)
    )

    if not inventory.empty:
        today_str = date.today().isoformat()

        st.dataframe(
            inventory.drop(columns=["id"]),
            use_container_width=True
        )

        st.subheader("Expiry alerts")

        for _, item in inventory.iterrows():
            try:
                expiry_date = date.fromisoformat(str(item["expiry"]))
                days_left = (expiry_date - date.today()).days

                if days_left < 0:
                    st.error(
                        f"Expired: {item['food']} "
                        f"({abs(days_left)} days ago)"
                    )
                elif days_left == 0:
                    st.warning(f"Expires today: {item['food']}")
                elif days_left <= 3:
                    st.warning(
                        f"{item['food']} expires in {days_left} day(s)"
                    )
                else:
                    st.success(
                        f"{item['food']} — {days_left} days remaining"
                    )
            except Exception:
                st.warning(f"Expiry date invalid for {item['food']}")

        item_to_delete = st.selectbox(
            "Select inventory item to delete",
            inventory["id"].tolist(),
            format_func=lambda x: (
                f"{inventory.loc[inventory['id'] == x, 'food'].iloc[0]} "
                f"(ID: {x})"
            )
        )

        if st.button("Delete selected inventory item"):
            db.execute(
                "DELETE FROM inventory WHERE id=? AND user_id=?",
                (item_to_delete, USER_ID)
            )
            db.commit()
            st.success("Inventory item deleted.")
            st.rerun()

        if st.button("Clear my entire inventory"):
            db.execute(
                "DELETE FROM inventory WHERE user_id=?",
                (USER_ID,)
            )
            db.commit()
            st.success("Your inventory cleared.")
            st.rerun()
    else:
        st.info("Your food inventory is empty.")
        # WEEKLY ANALYTICS
with tabs[4]:
    st.subheader("Weekly Nutrition Analytics")

    week_start = date.today() - timedelta(days=6)
    week_end = date.today()

    weekly = pd.read_sql_query(
        """
        SELECT day,
               SUM(calories) AS calories,
               SUM(protein) AS protein,
               SUM(carbs) AS carbs,
               SUM(fat) AS fat
        FROM meals
        WHERE user_id=? AND day BETWEEN ? AND ?
        GROUP BY day
        ORDER BY day
        """,
        db,
        params=(USER_ID, week_start.isoformat(), week_end.isoformat())
    )

    if not weekly.empty:
        weekly["day"] = pd.to_datetime(weekly["day"])

        st.line_chart(
            weekly.set_index("day")[["calories"]],
            y_label="Calories (kcal)"
        )

        st.line_chart(
            weekly.set_index("day")[["protein"]],
            y_label="Protein (g)"
        )

        st.line_chart(
            weekly.set_index("day")[["carbs"]],
            y_label="Carbohydrates (g)"
        )

        st.line_chart(
            weekly.set_index("day")[["fat"]],
            y_label="Fat (g)"
        )

        st.dataframe(weekly, use_container_width=True)

        st.metric(
            "Average daily calories",
            f"{weekly['calories'].mean():.0f} kcal"
        )

        st.metric(
            "Average daily protein",
            f"{weekly['protein'].mean():.1f} g"
        )
    else:
        st.info("Log meals to view your weekly analytics.")


# MEAL IDEAS
with tabs[5]:
    st.subheader("Indian Meal Ideas")

    meal_type = st.selectbox(
        "Choose meal type",
        ["Breakfast", "Lunch", "Dinner", "Snack"]
    )

    preference = st.selectbox(
        "Food preference",
        ["Vegetarian", "Non-vegetarian", "Vegan"]
    )

    if st.button("Generate meal ideas"):
        api_key = get_key()

        if not api_key:
            st.error("Please configure GEMINI_API_KEY in Streamlit Secrets.")
        else:
            try:
                client = genai.Client(api_key=api_key)

                prompt = f"""
Suggest 5 practical Indian {meal_type} meal ideas
for a {preference} food preference.

Include:
- Meal name
- Ingredients
- Approximate calories
- Approximate protein
- Simple preparation instructions

Nutrition is approximate. Return readable text.
"""

                response = client.models.generate_content(
                    model="gemini-3.5-flash-lite",
                    contents=prompt
                )

                st.markdown(response.text)

            except Exception as e:
                st.error(f"Meal idea generation failed: {e}")


# FRESHKEEP CHAT
with tabs[6]:
    st.subheader("FreshKeep AI Chat")

    st.write(
        "Ask about Indian food, nutrition estimates, food storage, "
        "meal planning, or healthy eating."
    )

    if "chat_history" not in st.session_state:
        st.session_state["chat_history"] = []

    for message in st.session_state["chat_history"]:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    user_message = st.chat_input("Ask FreshKeep AI...")

    if user_message:
        st.session_state["chat_history"].append(
            {
                "role": "user",
                "content": user_message
            }
        )

        with st.chat_message("user"):
            st.markdown(user_message)

        api_key = get_key()

        if not api_key:
            answer = (
                "Please configure GEMINI_API_KEY in Streamlit Cloud "
                "Settings → Secrets."
            )
        else:
            try:
                client = genai.Client(api_key=api_key)

                conversation = "\n".join(
                    [
                        f"{msg['role']}: {msg['content']}"
                        for msg in st.session_state["chat_history"][-10:]
                    ]
                )

                prompt = f"""
You are FreshKeep AI, a helpful assistant focused on:
Indian food, nutrition, food inventory, expiry prevention,
meal planning, and general healthy eating.

Provide clear and practical answers.
Do not diagnose medical conditions or replace professional medical advice.

Conversation:
{conversation}
"""

                response = client.models.generate_content(
                    model="gemini-3.5-flash-lite",
                    contents=prompt
                )

                answer = response.text

            except Exception as e:
                answer = f"AI response failed: {e}"

        st.session_state["chat_history"].append(
            {
                "role": "assistant",
                "content": answer
            }
        )

        with st.chat_message("assistant"):
            st.markdown(answer)


# GOALS
with tabs[7]:
    st.subheader("Nutrition Goals")

    current_goal = db.execute(
        """
        SELECT id, calories, protein
        FROM goals
        WHERE user_id=?
        ORDER BY id DESC
        LIMIT 1
        """,
        (USER_ID,)
    ).fetchone()

    if current_goal:
        goal_id = current_goal[0]
        current_calories = float(current_goal[1] or 2000)
        current_protein = float(current_goal[2] or 60)
    else:
        db.execute(
            """
            INSERT INTO goals(calories, protein, user_id)
            VALUES (?, ?, ?)
            """,
            (2000, 60, USER_ID)
        )
        db.commit()

        current_calories = 2000.0
        current_protein = 60.0

    with st.form("goals_form"):
        calorie_goal = st.number_input(
            "Daily calorie goal (kcal)",
            min_value=500.0,
            max_value=10000.0,
            value=current_calories
        )

        protein_goal = st.number_input(
            "Daily protein goal (g)",
            min_value=10.0,
            max_value=500.0,
            value=current_protein
        )

        if st.form_submit_button("Save goals"):
            db.execute(
                """
                UPDATE goals
                SET calories=?, protein=?
                WHERE user_id=?
                """,
                (calorie_goal, protein_goal, USER_ID)
            )

            db.commit()
            st.success("Your goals have been saved.")
            st.rerun()

    today_meals = pd.read_sql_query(
        """
        SELECT calories, protein
        FROM meals
        WHERE day=? AND user_id=?
        """,
        db,
        params=(date.today().isoformat(), USER_ID)
    )

    today_calories = (
        pd.to_numeric(today_meals["calories"], errors="coerce")
        .fillna(0)
        .sum()
    )

    today_protein = (
        pd.to_numeric(today_meals["protein"], errors="coerce")
        .fillna(0)
        .sum()
    )

    st.subheader("Today's progress")

    c1, c2 = st.columns(2)

    c1.metric(
        "Calories consumed",
        f"{today_calories:.0f} / {calorie_goal:.0f} kcal"
    )

    c2.metric(
        "Protein consumed",
        f"{today_protein:.1f} / {protein_goal:.1f} g"
    )

    calorie_progress = min(
        today_calories / calorie_goal if calorie_goal else 0,
        1.0
    )

    protein_progress = min(
        today_protein / protein_goal if protein_goal else 0,
        1.0
    )

    st.write("Calorie progress")
    st.progress(calorie_progress)

    st.write("Protein progress")
    st.progress(protein_progress)

    st.caption(
        "Nutrition goals are personal estimates, not medical prescriptions."
    )


# CLOSE DATABASE CONNECTION
db.close()
