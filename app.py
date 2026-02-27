import streamlit as st
import simpy
import random
import pandas as pd
import plotly.express as px
from fpdf import FPDF
import datetime

st.set_page_config(page_title="AKies Hub Digital Twin", layout="wide")

# --- 1. SIMULATION ENGINE ---
def truck_arrival(env, docks, forklifts, unload_time, log, daily_trucks, sim_start_datetime, arrival_interval, sim_days, enable_yms):
    truck_id = 1
    
    for day in range(sim_days):
        day_start_minute = day * 24 * 60 
        
        if env.now < day_start_minute:
            yield env.timeout(day_start_minute - env.now)
            
        last_arrival_time = env.now
        
        for _ in range(daily_trucks):
            if enable_yms:
                interval = random.uniform(arrival_interval * 0.95, arrival_interval * 1.05)
            else:
                interval = random.uniform(arrival_interval * 0.5, arrival_interval * 1.5)
            
            yield env.timeout(interval) 
            
            arrival_time = env.now
            actual_interval = arrival_time - last_arrival_time
            last_arrival_time = arrival_time
            
            env.process(unload_process(env, truck_id, docks, forklifts, unload_time, log, sim_start_datetime, actual_interval, arrival_time))
            truck_id += 1

def unload_process(env, truck_id, docks, forklifts, unload_time, log, sim_start_datetime, actual_interval, arrival_time):
    arrival_datetime = sim_start_datetime + datetime.timedelta(minutes=arrival_time)
    
    with docks.request() as dock_req:
        yield dock_req
        wait_for_dock = env.now - arrival_time
        
        with forklifts.request() as fork_req:
            yield fork_req
            wait_for_forklift = env.now - (arrival_time + wait_for_dock)
            
            unload_start_time = env.now
            unload_start_dt = sim_start_datetime + datetime.timedelta(minutes=unload_start_time)
            
            actual_unload_time = random.uniform(max(5, unload_time - 10), unload_time + 10)
            yield env.timeout(actual_unload_time)
            
            unload_end_time = env.now
            unload_end_dt = sim_start_datetime + datetime.timedelta(minutes=unload_end_time)
            
            log.append({
                "Truck": f"T-{truck_id}",
                "Date": arrival_datetime.strftime("%Y-%m-%d"),
                "Arrival Time": arrival_datetime.strftime("%H:%M"),
                "Interval (mins)": round(actual_interval, 1),
                "Dock Wait (mins)": round(wait_for_dock, 1),
                "Fork Wait (mins)": round(wait_for_forklift, 1),
                "Total Wait (mins)": round(wait_for_dock + wait_for_forklift, 1),
                "Unload Start": unload_start_dt.strftime("%m-%d %H:%M"),
                "Unload End": unload_end_dt.strftime("%m-%d %H:%M")
            })

# --- 2. DASHBOARD UI ---
st.title("🏭 AKies Hub Digital Twin & Optimizer")

col1, col2 = st.columns([1, 2.5])

with col1:
    st.header("⚙️ Hub Parameters")
    
    c_date, c_time = st.columns(2)
    start_date = c_date.date_input("Start Date", datetime.date.today())
    start_time = c_time.time_input("Start Time", datetime.time(8, 0))
    sim_days = st.number_input("Simulation Length (Days)", value=2, min_value=1, max_value=30)
    
    num_docks = st.slider("Loading Docks", 1, 10, 3)
    num_forklifts = st.slider("Heavy Forklifts", 1, 15, 4)
    daily_trucks = st.slider("Exact Trucks per Day", 5, 100, 25)
    shift_hours = st.slider("Receiving Shift (Hours)", 4, 24, 8)
    unload_time = st.slider("Avg Unload Time (mins)", 10, 120, 60)
    
    st.divider()
    st.header("🧠 Smart Solutions")
    enable_yms = st.toggle("Enable YMS (Time-Slotting)", help="Forces strict delivery appointments instead of random arrivals.")

with col2:
    if st.button("🚀 Run Simulation", type="primary", use_container_width=True):
        with st.spinner("Simulating operations..."):
            sim_start_datetime = datetime.datetime.combine(start_date, start_time)
            
            total_trucks = daily_trucks * sim_days
            target_interval = (shift_hours * 60) / daily_trucks 
            
            log = []
            env = simpy.Environment()
            
            docks = simpy.Resource(env, capacity=num_docks)
            forklifts = simpy.Resource(env, capacity=num_forklifts)
            
            env.process(truck_arrival(env, docks, forklifts, unload_time, log, daily_trucks, sim_start_datetime, target_interval, sim_days, enable_yms))
            env.run() 
            
            if log:
                st.session_state['sim_data'] = pd.DataFrame(log)
                st.session_state['sim_params'] = {
                    "docks": num_docks, "forklifts": num_forklifts,
                    "total_trucks": total_trucks, "unload_time": unload_time, "days": sim_days,
                    "shift_hours": shift_hours, "daily_trucks": daily_trucks,
                    "yms": enable_yms
                }
                
# --- 3. RESULTS DISPLAY & PDF EXPORT ---
if 'sim_data' in st.session_state:
    df = st.session_state['sim_data']
    params = st.session_state['sim_params']
    
    avg_wait = df["Total Wait (mins)"].mean()
    max_wait = df["Total Wait (mins)"].max()
    actual_avg_interval = df["Interval (mins)"].mean()
    
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Trucks", len(df))
    c2.metric("Avg Arrival Interval", f"{actual_avg_interval:.1f} mins")
    
    if avg_wait > 60:
        c3.metric("Avg Wait", f"{avg_wait:.1f} mins", delta="Bottleneck", delta_color="inverse")
        st.error("⚠️ **Severe Bottleneck!** The current manual system is failing.")
    else:
        c3.metric("Avg Wait", f"{avg_wait:.1f} mins", delta="Optimal", delta_color="normal")
        st.success("✅ **Flow Optimal.** The logistical network is stable.")
    
    c4.metric("Maximum Delay", f"{max_wait:.1f} mins")
    
    if params['yms']:
        st.info("💡 **Active Tech:** Yard Management System (YMS) Time-Slotting is active. Trucks are arriving on a strict schedule.")
    
    fig = px.histogram(df, x="Total Wait (mins)", nbins=30, title="Wait Time Distribution", color_discrete_sequence=['#3b82f6'])
    st.plotly_chart(fig, use_container_width=True)
    
    with st.expander("📄 View Detailed Daily Log"):
        st.dataframe(df, use_container_width=True)
        
    st.divider()
    st.subheader("📄 Export Audit Report")
    
    # Generate the PDF in the background automatically
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    
    pdf.set_font("Helvetica", 'B', 16)
    pdf.cell(190, 10, "AKies Hub - Shift-Based Arrival Audit", ln=1, align='C')
    pdf.ln(5)
    
    pdf.set_font("Helvetica", 'B', 10)
    pdf.cell(190, 6, f"Simulated Days: {params['days']} | Trucks/Day: {params['daily_trucks']} | Shift: {params['shift_hours']} hrs", ln=1)
    pdf.cell(190, 6, f"Docks: {params['docks']} | Forklifts: {params['forklifts']} | Avg Unload: {params['unload_time']} mins", ln=1)
    pdf.cell(190, 6, f"YMS Active: {'Yes' if params['yms'] else 'No'} | Avg Wait: {avg_wait:.1f} mins", ln=1)
    pdf.ln(5)
    
    pdf.set_font("Helvetica", 'B', 8)
    pdf.cell(12, 8, "Truck", 1)
    pdf.cell(18, 8, "Date", 1)
    pdf.cell(12, 8, "Arriv", 1)
    pdf.cell(12, 8, "Intrv", 1)
    pdf.cell(16, 8, "Dock Wt", 1)
    pdf.cell(16, 8, "Fork Wt", 1)
    pdf.cell(18, 8, "Tot Wait", 1)
    pdf.cell(26, 8, "Unld Start", 1)
    pdf.cell(26, 8, "Unld End", 1, 1)
    
    pdf.set_font("Helvetica", '', 8)
    for index, row in df.iterrows():
        pdf.cell(12, 8, str(row['Truck']), 1)
        pdf.cell(18, 8, str(row['Date'])[5:], 1) 
        pdf.cell(12, 8, str(row['Arrival Time']), 1)
        pdf.cell(12, 8, f"{row['Interval (mins)']:.0f}", 1)
        pdf.cell(16, 8, f"{row['Dock Wait (mins)']:.0f}", 1)
        pdf.cell(16, 8, f"{row['Fork Wait (mins)']:.0f}", 1)
        pdf.cell(18, 8, f"{row['Total Wait (mins)']:.0f}", 1)
        pdf.cell(26, 8, str(row['Unload Start']), 1)
        pdf.cell(26, 8, str(row['Unload End']), 1, 1)

    # Ready to download instantly
    st.download_button(
        label="📥 Download Detailed Report", 
        data=bytes(pdf.output()), 
        file_name="AKies_Optimized_Logistics_Audit.pdf", 
        mime="application/pdf"
    )
