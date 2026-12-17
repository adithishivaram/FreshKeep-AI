import streamlit as st
import sqlite3
from datetime import date, datetime, timedelta

st.set_page_config(page_title="FreshKeep AI", page_icon="🥗", layout="wide")
DB="freshkeep.db"

# Approximate nutrition values per 100 g/ml; use package labels for accuracy.
FOODS={
    "Rice, cooked":(130,2.7),"Egg, boiled":(155,13.0),"Chicken breast, cooked":(165,31.0),
    "Milk":(61,3.2),"Curd, plain":(98,3.5),"Paneer":(265,18.3),
    "Dal, cooked":(116,7.5),"Chapati":(297,9.0),"Oats, dry":(389,16.9),
    "Banana":(89,1.1),"Apple":(52,0.3),"Bread":(265,9.0),
    "Peanuts":(567,25.8),"Tofu":(76,8.0),"Potato, boiled":(87,1.9),
    "Generic food (enter label values)":(0,0)
}

def connect():
    con=sqlite3.connect(DB)
    con.execute("""CREATE TABLE IF NOT EXISTS meals(
      id INTEGER PRIMARY KEY, day TEXT, food TEXT, grams REAL, calories REAL, protein REAL)""")
    con.execute("""CREATE TABLE IF NOT EXISTS inventory(
      id INTEGER PRIMARY KEY, item TEXT, quantity TEXT, expiry TEXT, notes TEXT)""")
    con.execute("""CREATE TABLE IF NOT EXISTS health(
      day TEXT PRIMARY KEY, weight REAL, water_ml REAL, activity_min REAL, notes TEXT)""")
    con.commit()
    return con

con=connect()
today=date.today().isoformat()
st.title("🥗 FreshKeep AI")
st.subheader("Daily Nutrition, Health & Food Expiry Tracker")
st.write("Log meals, estimate calories and protein, track basic daily health metrics, and monitor food expiry dates.")

tabs=st.tabs(["🍽️ Nutrition & Daily Intake","❤️ Daily Health","🧊 Food Expiry Inventory","📊 History"])

with tabs[0]:
    st.header("Log a meal")
    a,b,c=st.columns(3)
    with a:
        food=st.selectbox("Food",list(FOODS.keys()))
        grams=st.number_input("Amount consumed (grams/ml)",min_value=1.0,value=100.0,step=25.0)
    with b:
        if food=="Generic food (enter label values)":
            kcal100=st.number_input("Calories per 100g/ml",min_value=0.0,value=0.0)
            protein100=st.number_input("Protein per 100g/ml",min_value=0.0,value=0.0)
        else:
            kcal100,protein100=FOODS[food]
            st.metric("Estimated calories / 100g",f"{kcal100:.0f} kcal")
            st.metric("Estimated protein / 100g",f"{protein100:.1f} g")
    with c:
        meal_date=st.date_input("Date consumed",value=date.today(),key="mealdate")
        calories=grams*kcal100/100
        protein=grams*protein100/100
        st.metric("This serving",f"{calories:.0f} kcal")
        st.metric("Protein",f"{protein:.1f} g")
    if st.button("Add meal to daily log",type="primary"):
        con.execute("INSERT INTO meals(day,food,grams,calories,protein) VALUES(?,?,?,?,?)",
                    (meal_date.isoformat(),food,grams,calories,protein))
        con.commit()
        st.success("Meal saved.")

    selected=st.date_input("View intake for date",value=date.today(),key="viewmeal")
    rows=con.execute("SELECT id,food,grams,calories,protein FROM meals WHERE day=? ORDER BY id DESC",(selected.isoformat(),)).fetchall()
    totalcal=sum(r[3] for r in rows); totalprot=sum(r[4] for r in rows)
    x,y=st.columns(2)
    x.metric("Total calories",f"{totalcal:.0f} kcal")
    y.metric("Total protein",f"{totalprot:.1f} g")
    st.caption("Nutrition values are approximate generic estimates. Prefer package labels or verified food composition data, especially for recipes and mixed dishes.")
    if rows:
        st.dataframe([{"Food":r[1],"Amount":f"{r[2]:g} g/ml","Calories":round(r[3]),"Protein (g)":round(r[4],1)} for r in rows],use_container_width=True)
        del_id=st.selectbox("Meal ID to delete", [r[0] for r in rows],key="mealdelete")
        if st.button("Delete selected meal"):
            con.execute("DELETE FROM meals WHERE id=?",(del_id,));con.commit();st.rerun()
    else: st.info("No meal entries for this date yet.")

with tabs[1]:
    st.header("Daily health check-in")
    prior=con.execute("SELECT weight,water_ml,activity_min,notes FROM health WHERE day=?",(today,)).fetchone()
    p,q,r=st.columns(3)
    with p: weight=st.number_input("Weight (kg)",min_value=0.0,value=float(prior[0]) if prior and prior[0] else 0.0,step=0.1)
    with q: water=st.number_input("Water consumed (ml)",min_value=0.0,value=float(prior[1]) if prior and prior[1] else 0.0,step=250.0)
    with r: activity=st.number_input("Physical activity (minutes)",min_value=0.0,value=float(prior[2]) if prior and prior[2] else 0.0,step=5.0)
    notes=st.text_area("Daily notes (optional)",value=prior[3] if prior and prior[3] else "",placeholder="Energy, sleep, general notes…")
    if st.button("Save today's health check-in"):
        con.execute("INSERT OR REPLACE INTO health(day,weight,water_ml,activity_min,notes) VALUES(?,?,?,?,?)",
                    (today,weight,water,activity,notes));con.commit();st.success("Health check-in saved.")
    st.caption("This is a personal log, not a diagnosis or medical recommendation. Avoid using weight or calorie totals as a substitute for professional advice.")

with tabs[2]:
    st.header("Food expiry inventory")
    with st.form("inventoryform"):
        item=st.text_input("Food item name",placeholder="e.g., Milk, bread, spinach")
        qty=st.text_input("Quantity",placeholder="e.g., 1 packet")
        exp=st.date_input("Expiry / best-before date",value=date.today()+timedelta(days=5))
        storage=st.text_input("Storage notes",placeholder="e.g., Refrigerate after opening")
        submitted=st.form_submit_button("Add to inventory")
    if submitted:
        if item.strip():
            con.execute("INSERT INTO inventory(item,quantity,expiry,notes) VALUES(?,?,?,?)",
                        (item.strip(),qty.strip(),exp.isoformat(),storage.strip()));con.commit();st.success("Inventory item saved.")
        else: st.warning("Please enter an item name.")
    inv=con.execute("SELECT id,item,quantity,expiry,notes FROM inventory ORDER BY expiry").fetchall()
    if inv:
        for rid,name,quantity,expiry,notes in inv:
            days=(date.fromisoformat(expiry)-date.today()).days
            status="Past date—verify" if days<0 else ("Use soon" if days<=3 else "Not urgent")
            with st.container(border=True):
                cc1,cc2,cc3=st.columns([2,2,1])
                cc1.markdown(f"**{name}**")
                cc1.caption(quantity or "Quantity not specified")
                cc2.write(f"{expiry} · {status} ({days} day(s))")
                cc2.caption(notes)
                if cc3.button("Remove",key=f"inv{rid}"):
                    con.execute("DELETE FROM inventory WHERE id=?",(rid,));con.commit();st.rerun()
    else: st.info("No inventory items yet.")
    st.caption("Best-before and use-by dates differ. The app does not determine food safety; follow package directions and verify dates.")

with tabs[3]:
    st.header("Recent logs")
    recent=con.execute("SELECT day, SUM(calories), SUM(protein) FROM meals GROUP BY day ORDER BY day DESC LIMIT 14").fetchall()
    if recent:
        st.dataframe([{"Date":r[0],"Calories (kcal)":round(r[1] or 0),"Protein (g)":round(r[2] or 0,1)} for r in recent],use_container_width=True)
    healthrows=con.execute("SELECT day,weight,water_ml,activity_min,notes FROM health ORDER BY day DESC LIMIT 14").fetchall()
    if healthrows:
        st.subheader("Health check-ins")
        st.dataframe([{"Date":r[0],"Weight (kg)":r[1],"Water (ml)":r[2],"Activity (min)":r[3],"Notes":r[4]} for r in healthrows],use_container_width=True)

st.sidebar.info("Data is stored locally in freshkeep.db on the computer running the app. Back up this file if needed.")
