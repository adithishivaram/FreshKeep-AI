
import streamlit as st
import sqlite3
from datetime import date, timedelta
import pandas as pd

st.set_page_config(page_title="FreshKeep AI", page_icon="🥗", layout="wide")

DB = "freshkeep.db"

FOODS = {
    "Rice, cooked": (130, 2.7),
    "Egg, boiled": (155, 13.0),
    "Chicken breast, cooked": (165, 31.0),
    "Milk": (61, 3.2),
    "Curd": (98, 3.5),
    "Paneer": (265, 18.3),
    "Dal, cooked": (116, 7.5),
    "Chapati": (297, 9.0),
    "Oats": (389, 16.9),
    "Banana": (89, 1.1),
    "Apple": (52, 0.3),
    "Bread": (265, 9.0),
    "Peanuts": (567, 25.8),
    "Tofu": (76, 8.0),
    "Potato, boiled": (87, 1.9),
    "Custom food": (0, 0)
}


def connect():
    con = sqlite3.connect(DB, check_same_thread=False)

    con.execute("""
        CREATE TABLE IF NOT EXISTS meals(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            day TEXT,
            food TEXT,
            grams REAL,
            calories REAL,
            protein REAL
        )
    """)

    con.execute("""
        CREATE TABLE IF NOT EXISTS health(
            day TEXT PRIMARY KEY,
            weight REAL,
            water_ml REAL,
            activity_min REAL,
            notes TEXT
        )
    """)

    con.execute("""
        CREATE TABLE IF NOT EXISTS inventory(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item TEXT,
            quantity TEXT,
            expiry TEXT,
            notes TEXT
        )
    """)

    con.execute("""
        CREATE TABLE IF NOT EXISTS goals(
            day TEXT PRIMARY KEY,
            calorie_goal REAL,
            protein_goal REAL
        )
    """)

    con.commit()
    return con


con = connect()
today = date.today()

st.title("🥗 FreshKeep AI")
st.subheader("Your Personal Nutrition, Health & Food Expiry Assistant")

st.write(
    "Track meals, estimate calories and protein, monitor health, "
    "and manage food expiry dates."
)

tabs = st.tabs([
    "🍽️ Nutrition & Goals",
    "❤️ Health Tracker",
    "🧊 Food Inventory",
    "📈 Weekly Analytics",
    "🍲 Meal Suggestions",
    "📷 Food Image Recognition",
    "💬 FreshKeep Chatbot"
])

# ---------------- NUTRITION TRACKER ----------------

with tabs[0]:

    st.header("Meal Logging")

    col1, col2, col3 = st.columns(3)

    with col1:
        food = st.selectbox("Select Food", list(FOODS.keys()))

        grams = st.number_input(
            "Amount consumed (g/ml)",
            min_value=1.0,
            value=100.0,
            step=25.0
        )

    with col2:
        if food == "Custom food":

            kcal100 = st.number_input(
                "Calories per 100g",
                min_value=0.0
            )

            protein100 = st.number_input(
                "Protein per 100g",
                min_value=0.0
            )

        else:
            kcal100, protein100 = FOODS[food]

            st.metric("Calories per 100g", f"{kcal100} kcal")
            st.metric("Protein per 100g", f"{protein100} g")

    with col3:
        meal_date = st.date_input("Consumed on", value=today)

        calories = kcal100 * grams / 100
        protein = protein100 * grams / 100

        st.metric("Serving Calories", f"{calories:.0f} kcal")
        st.metric("Serving Protein", f"{protein:.1f} g")

    if st.button("Save Meal", type="primary"):

        con.execute("""
            INSERT INTO meals(day, food, grams, calories, protein)
            VALUES (?, ?, ?, ?, ?)
        """, (
            meal_date.isoformat(),
            food,
            grams,
            calories,
            protein
        ))

        con.commit()
        st.success("Meal saved successfully!")

    st.divider()

    selected_date = st.date_input(
        "Review Daily Intake",
        value=today,
        key="review_date"
    )

    rows = con.execute("""
        SELECT id, food, grams, calories, protein
        FROM meals
        WHERE day = ?
        ORDER BY id DESC
    """, (selected_date.isoformat(),)).fetchall()

    total_calories = sum(row[3] for row in rows)
    total_protein = sum(row[4] for row in rows)

    col1, col2 = st.columns(2)

    col1.metric("Daily Calories", f"{total_calories:.0f} kcal")
    col2.metric("Daily Protein", f"{total_protein:.1f} g")

    st.subheader("🎯 Personalized Nutrition Goals")

    saved_goal = con.execute("""
        SELECT calorie_goal, protein_goal
        FROM goals
        WHERE day = ?
    """, (selected_date.isoformat(),)).fetchone()

    default_calories = saved_goal[0] if saved_goal else 2000.0
    default_protein = saved_goal[1] if saved_goal else 60.0

    calorie_goal = st.number_input(
        "Daily Calorie Goal",
        min_value=1.0,
        value=float(default_calories),
        key="calorie_goal"
    )

    protein_goal = st.number_input(
        "Daily Protein Goal (g)",
        min_value=1.0,
        value=float(default_protein),
        key="protein_goal"
    )

    if st.button("Save Nutrition Goals"):

        con.execute("""
            INSERT OR REPLACE INTO goals
            (day, calorie_goal, protein_goal)
            VALUES (?, ?, ?)
        """, (
            selected_date.isoformat(),
            calorie_goal,
            protein_goal
        ))

        con.commit()
        st.success("Goals saved!")

    st.write("Calorie Progress")
    st.progress(min(total_calories / calorie_goal, 1.0))

    st.write("Protein Progress")
    st.progress(min(total_protein / protein_goal, 1.0))

    if rows:

        st.dataframe(
            pd.DataFrame([
                {
                    "Food": row[1],
                    "Quantity (g)": row[2],
                    "Calories": round(row[3]),
                    "Protein (g)": round(row[4], 1)
                }
                for row in rows
            ]),
            use_container_width=True
        )

        delete_id = st.selectbox(
            "Select Meal ID to Delete",
            [row[0] for row in rows]
        )

        if st.button("Delete Meal"):
            con.execute(
                "DELETE FROM meals WHERE id = ?",
                (delete_id,)
            )
            con.commit()
            st.rerun()

# ---------------- HEALTH TRACKER ----------------

with tabs[1]:

    st.header("❤️ Daily Health Tracker")

    existing = con.execute("""
        SELECT weight, water_ml, activity_min, notes
        FROM health
        WHERE day = ?
    """, (today.isoformat(),)).fetchone()

    col1, col2, col3 = st.columns(3)

    weight = col1.number_input(
        "Weight (kg)",
        min_value=0.0,
        value=float(existing[0]) if existing and existing[0] else 0.0
    )

    water = col2.number_input(
        "Water Intake (ml)",
        min_value=0.0,
        value=float(existing[1]) if existing and existing[1] else 0.0
    )

    activity = col3.number_input(
        "Activity Minutes",
        min_value=0.0,
        value=float(existing[2]) if existing and existing[2] else 0.0
    )

    notes = st.text_area(
        "Daily Health Notes",
        value=existing[3] if existing and existing[3] else ""
    )

    if st.button("Save Health Record"):

        con.execute("""
            INSERT OR REPLACE INTO health
            (day, weight, water_ml, activity_min, notes)
            VALUES (?, ?, ?, ?, ?)
        """, (
            today.isoformat(),
            weight,
            water,
            activity,
            notes
        ))

        con.commit()
        st.success("Health record saved!")

    health_records = con.execute("""
        SELECT day, weight, water_ml, activity_min, notes
        FROM health
        ORDER BY day DESC
        LIMIT 30
    """).fetchall()

    if health_records:

        st.subheader("Health History")

        st.dataframe(
            pd.DataFrame(health_records, columns=[
                "Date",
                "Weight (kg)",
                "Water (ml)",
                "Activity (min)",
                "Notes"
            ]),
            use_container_width=True
        )

# ---------------- FOOD INVENTORY ----------------

with tabs[2]:

    st.header("🧊 Food Expiry Tracker")

    with st.form("inventory_form"):

        item = st.text_input("Food Item")
        quantity = st.text_input("Quantity")

        expiry = st.date_input(
            "Expiry Date",
            value=today + timedelta(days=5)
        )

        storage_notes = st.text_input("Storage Notes")

        submit = st.form_submit_button("Add Food Item")

    if submit:

        if item.strip():

            con.execute("""
                INSERT INTO inventory(item, quantity, expiry, notes)
                VALUES (?, ?, ?, ?)
            """, (
                item.strip(),
                quantity,
                expiry.isoformat(),
                storage_notes
            ))

            con.commit()
            st.success("Food item added!")

        else:
            st.warning("Enter a food item.")

    inventory = con.execute("""
        SELECT id, item, quantity, expiry, notes
        FROM inventory
        ORDER BY expiry
    """).fetchall()

    if inventory:

        for row in inventory:

            item_id, name, qty, exp, notes = row

            days_left = (
                date.fromisoformat(exp) - today
            ).days

            if days_left < 0:
                status = "🚨 Past date — verify"

            elif days_left <= 3:
                status = "🔔 Use soon"

            else:
                status = "✅ Not urgent"

            with st.container(border=True):

                col1, col2, col3 = st.columns([2, 2, 1])

                col1.markdown(f"### {name}")
                col1.write(f"Quantity: {qty}")

                col2.write(f"Expiry: {exp}")
                col2.write(status)
                col2.caption(notes)

                if col3.button("Remove", key=f"remove_{item_id}"):

                    con.execute(
                        "DELETE FROM inventory WHERE id = ?",
                        (item_id,)
                    )

                    con.commit()
                    st.rerun()

# ---------------- WEEKLY ANALYTICS ----------------

with tabs[3]:

    st.header("📈 Weekly Health Analytics")

    start_date = today - timedelta(days=6)

    meals = con.execute("""
        SELECT day, SUM(calories), SUM(protein)
        FROM meals
        WHERE day >= ? AND day <= ?
        GROUP BY day
        ORDER BY day
    """, (
        start_date.isoformat(),
        today.isoformat()
    )).fetchall()

    df = pd.DataFrame(
        meals,
        columns=["Date", "Calories", "Protein"]
    )

    if not df.empty:

        df["Date"] = pd.to_datetime(df["Date"])

        st.subheader("Calories Per Day")
        st.line_chart(df.set_index("Date")["Calories"])

        st.subheader("Protein Per Day")
        st.bar_chart(df.set_index("Date")["Protein"])

    else:
        st.info("Add meals to view weekly analytics.")

    health = con.execute("""
        SELECT day, water_ml, activity_min
        FROM health
        WHERE day >= ? AND day <= ?
        ORDER BY day
    """, (
        start_date.isoformat(),
        today.isoformat()
    )).fetchall()

    hdf = pd.DataFrame(
        health,
        columns=["Date", "Water", "Activity"]
    )

    if not hdf.empty:

        hdf["Date"] = pd.to_datetime(hdf["Date"])

        st.subheader("Water Intake")
        st.line_chart(hdf.set_index("Date")["Water"])

        st.subheader("Physical Activity")
        st.bar_chart(hdf.set_index("Date")["Activity"])

# ---------------- MEAL SUGGESTIONS ----------------

with tabs[4]:

    st.header("🍲 Meal Suggestions")

    inventory_items = [
        row[1].lower()
        for row in con.execute(
            "SELECT id, item, quantity, expiry, notes FROM inventory"
        ).fetchall()
    ]

    recipes = [
        ("Egg Rice Bowl", ["egg", "rice"]),
        ("Dal with Chapati", ["dal", "chapati"]),
        ("Paneer Chapati Wrap", ["paneer", "chapati"]),
        ("Oats and Banana", ["oat", "banana"]),
        ("Curd Rice", ["curd", "rice"]),
        ("Tofu Rice Bowl", ["tofu", "rice"])
    ]

    found = False

    for recipe, ingredients in recipes:

        if all(
            any(ingredient in item for item in inventory_items)
            for ingredient in ingredients
        ):

            st.success(f"🍽️ {recipe}")
            found = True

    if not found:

        st.info(
            "Add ingredients like rice, eggs, dal, "
            "chapati, paneer, oats, or banana to inventory."
        )

# ---------------- FOOD IMAGE RECOGNITION ----------------

with tabs[5]:

    st.header("📷 Food Image Recognition")

    image = st.file_uploader(
        "Upload Food Image",
        type=["png", "jpg", "jpeg"]
    )

    if image:

        st.image(image, width=350)

        st.info(
            "This prototype displays uploaded images. "
            "Real AI image classification needs a connected model."
        )

        manual_food = st.selectbox(
            "Select identified food manually",
            list(FOODS.keys())
        )

        amount = st.number_input(
            "Estimated Portion (g)",
            min_value=1.0,
            value=100.0
        )

        if manual_food != "Custom food":

            kcal, protein = FOODS[manual_food]

            st.metric(
                "Estimated Calories",
                f"{kcal * amount / 100:.0f} kcal"
            )

            st.metric(
                "Estimated Protein",
                f"{protein * amount / 100:.1f} g"
            )

# ---------------- CHATBOT ----------------

with tabs[6]:

    st.header("💬 FreshKeep AI Chatbot")

    question = st.text_input(
        "Ask FreshKeep",
        placeholder="How much protein did I consume today?"
    )

    if st.button("Ask AI"):

        q = question.lower()

        totals = con.execute("""
            SELECT SUM(calories), SUM(protein)
            FROM meals
            WHERE day = ?
        """, (today.isoformat(),)).fetchone()

        calories = totals[0] or 0
        protein = totals[1] or 0

        inventory = con.execute("""
            SELECT item, expiry
            FROM inventory
            ORDER BY expiry
        """).fetchall()

        if "protein" in q:

            st.info(
                f"Your logged protein intake today is "
                f"approximately {protein:.1f} g."
            )

        elif "calorie" in q:

            st.info(
                f"Your logged calorie intake today is "
                f"approximately {calories:.0f} kcal."
            )

        elif "expir" in q or "soon" in q:

            near = [
                f"{name}: {exp}"
                for name, exp in inventory
                if (date.fromisoformat(exp) - today).days <= 3
            ]

            st.info(
                "Items needing attention: "
                + (", ".join(near) if near else "None found.")
            )

        elif "meal" in q or "suggest" in q:

            st.info(
                "Open the Meal Suggestions tab to find "
                "ideas based on your inventory."
            )

        elif "health" in q or "water" in q:

            health = con.execute("""
                SELECT weight, water_ml, activity_min, notes
                FROM health
                WHERE day = ?
            """, (today.isoformat(),)).fetchone()

            st.info(
                f"Today's health record: {health}"
                if health else
                "No health record saved today."
            )

        else:

            st.info(
                "Try asking about protein, calories, "
                "expiry, meal suggestions, or health."
            )

st.sidebar.title("🥗 FreshKeep AI")
st.sidebar.write("Nutrition • Health • Food Expiry")

st.sidebar.warning(
    "Nutrition values are estimates. "
    "This application is not medical advice."
)
