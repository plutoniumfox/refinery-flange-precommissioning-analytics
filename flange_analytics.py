import pandas as pd
import numpy as np
import re
import warnings
warnings.filterwarnings("ignore")

# ==============================================================================
# 1. CONFIGURATION & ANONYMIZATION MAPPING
# ==============================================================================
DPR_FILE = "VNIPRO DPR.xlsx"
EQUIP_FILE = "Column & Vessel.xlsx"
ALLIED_FILE = "Allied Area  Torquing, Cold box Erection bal, ROGC golden Joints.xlsx"

AREA_ANON = {
    "UPR-5": "UNIT-01 (Main Process)",
    "UPR-6": "UNIT-02 (Cracking Sec-A)",
    "UPR-7": "UNIT-03 (Cracking Sec-B)",
    "UPR-8": "UNIT-04 (Fractionation)",
    "UPR-10": "UNIT-05 (Offsites)",
    "SULZER SCOPE": "UNIT-06 (Tower Internals)",
    "EQUIPMENT": "UNIT-07 (Static Vessels)",
    "FURNACE": "UNIT-08 (Fired Heaters)",
    "LEAK TEST": "UNIT-09 (Leak Rectification)"
}

# ==============================================================================
# 2. PARSE & CLEAN DAILY TORQUING DPR LOGS
# ==============================================================================
def parse_daily_dpr(filepath):
    dpr_raw = pd.read_excel(filepath, sheet_name="TORQUING GANG DPR ", header=None)
    daily_records = []
    current_date = None

    for _, row in dpr_raw.iterrows():
        col1 = str(row[1]).strip() if pd.notna(row[1]) else ""
        if col1.upper() == "DATE":
            current_date = pd.to_datetime(row[2], errors="coerce")
            continue

        raw_area = str(row[0]).strip() if pd.notna(row[0]) else ""
        if raw_area in ["", "AREA", "TOTAL"] or current_date is None:
            continue

        scope_num = pd.to_numeric(row[1], errors="coerce")
        prog_val = pd.to_numeric(row[2], errors="coerce")
        bal_val = pd.to_numeric(row[3], errors="coerce")
        crews_val = pd.to_numeric(row[4], errors="coerce")
        remarks_val = str(row[5]).strip() if pd.notna(row[5]) else ""

        prog = 0.0 if pd.isna(prog_val) else float(prog_val)
        crews = 0.0 if pd.isna(crews_val) else float(crews_val)

        clean_remark = ""
        if "scope revised" in remarks_val.lower():
            clean_remark = "Scope Revision Logged"
        elif "30\"" in remarks_val:
            clean_remark = "Large-Bore 30-in 300# Execution"
        elif "24\"" in remarks_val:
            clean_remark = "Column Manhole 24-in 300# Execution"

        daily_records.append({
            "Date": current_date.strftime("%Y-%m-%d"),
            "Unit_ID": AREA_ANON.get(raw_area, raw_area),
            "Active_Scope": scope_num,
            "Flanges_Completed": prog,
            "Remaining_Balance": bal_val,
            "Crews_Deployed": crews,
            "Productivity_Flanges_Per_Crew": round(prog / crews, 2) if crews > 0 else 0.0,
            "Activity_Note": clean_remark
        })

    df_dpr = pd.DataFrame(daily_records)
    df_dpr = df_dpr.sort_values(["Unit_ID", "Date"]).reset_index(drop=True)
    df_dpr["Cumulative_Completed"] = df_dpr.groupby("Unit_ID")["Flanges_Completed"].cumsum()
    return df_dpr

# ==============================================================================
# 3. PREDICTIVE UNIT FORECAST & BOTTLENECK ENGINE
# ==============================================================================
def build_unit_forecast(df_dpr):
    as_of_dt = pd.to_datetime(df_dpr["Date"]).max()
    cutoff_14d = as_of_dt - pd.Timedelta(days=14)
    summary_rows = []

    for unit, grp in df_dpr.groupby("Unit_ID"):
        grp = grp.sort_values("Date")
        total_done = grp["Flanges_Completed"].sum()
        total_crew_days = grp["Crews_Deployed"].sum()
        last_bal = grp["Remaining_Balance"].dropna().iloc[-1] if grp["Remaining_Balance"].notna().any() else np.nan

        recent_crews = grp.tail(3)["Crews_Deployed"].mean()
        overall_rate = round(total_done / total_crew_days, 2) if total_crew_days > 0 else 0.0

        rec = grp[pd.to_datetime(grp["Date"]) >= cutoff_14d]
        rec_rate = (
            round(rec["Flanges_Completed"].sum() / rec["Crews_Deployed"].sum(), 2)
            if rec["Crews_Deployed"].sum() > 0
            else overall_rate
        )

        daily_burn = rec_rate * max(recent_crews, 1.0) if rec_rate > 0 else 0.0

        if pd.isna(last_bal):
            est_days, pred_date, risk_status, pct_comp = np.nan, "", "Ongoing Punch/Leak Support", np.nan
        elif last_bal <= 0:
            est_days = 0
            pred_date = grp[grp["Flanges_Completed"] > 0]["Date"].max()
            risk_status, pct_comp = "Completed", 100.0
        elif total_done == 0:
            est_days, pred_date, risk_status, pct_comp = np.nan, "TBD (Not Mobilized)", "Not Started (Critical Backlog)", 0.0
        else:
            est_days = int(np.ceil(last_bal / max(daily_burn, 1.0)))
            pred_date = (as_of_dt + pd.Timedelta(days=est_days)).strftime("%Y-%m-%d")
            pct_comp = round((total_done / (total_done + last_bal)) * 100, 1)
            if est_days > 20:
                risk_status = "Critical Delay (>20d)"
            elif est_days > 7:
                risk_status = "At Risk (8-20d)"
            else:
                risk_status = "On Track (<=7d)"

        summary_rows.append({
            "Unit_ID": unit,
            "Flanges_Completed": int(total_done),
            "Remaining_Balance": int(last_bal) if pd.notna(last_bal) else 0,
            "Pct_Complete": pct_comp if pd.notna(pct_comp) else 0.0,
            "Total_Crew_Days": int(total_crew_days),
            "Avg_Crews_Recent": round(recent_crews, 1),
            "Overall_Flanges_Per_CrewDay": overall_rate,
            "Recent_14d_Flanges_Per_CrewDay": rec_rate,
            "Est_Days_To_Finish": int(est_days) if pd.notna(est_days) else None,
            "Predicted_Completion_Date": pred_date,
            "Schedule_Risk_Status": risk_status
        })

    return pd.DataFrame(summary_rows)

# ==============================================================================
# 4. MECHANICAL COMPLEXITY & BOLT SCOPE MODELING (ASME PCC-1 LOGIC)
# ==============================================================================
def build_bolt_scope(equip_file, allied_file):
    scope_items = []

    # Static Vessels
    ves_df = pd.read_excel(equip_file, sheet_name="vessel")
    ves_df.columns = [c.strip() for c in ves_df.columns]
    ves_df = ves_df[ves_df["Manhole size ( in inch)"].notna()].copy()
    ves_df["Cracker/Alied"] = ves_df["Cracker/Alied"].ffill()
    ves_df["Qty"] = pd.to_numeric(ves_df["Qty"], errors="coerce").fillna(1)
    ves_df["Size_Clean"] = (
        ves_df["Manhole size ( in inch)"]
        .astype(str)
        .str.extract(r"(\d+(?:\.\d+)?)")[0]
        .astype(float)
        .fillna(24.0)
    )

    for _, r in ves_df.iterrows():
        sz = float(r["Size_Clean"])
        rt = float(r["Rating"]) if pd.notna(r["Rating"]) else 150.0
        qty = int(r["Qty"])
        bolts = 20 if rt == 150 else (24 if rt == 300 else 28)
        scope_items.append({
            "Scope_Category": "Static Vessels",
            "Sub_Area": "Main Process" if str(r["Cracker/Alied"]).strip().lower() == "cracker" else "Allied/Furnace",
            "Size_Inch": sz,
            "Rating_Class": f"{int(rt)}#",
            "Joint_Count": qty,
            "Bolt_Count": qty * bolts
        })

    # Fractionation Columns
    col_df = pd.read_excel(equip_file, sheet_name="column", skiprows=1)
    col_df.columns = [c.strip() for c in col_df.columns]
    col_df = col_df[col_df["Manholes"].notna() & col_df["Size"].notna()].copy()
    col_df["Size_Inch"] = col_df["Size"].astype(str).str.extract(r"(\d+)")[0].astype(float)
    col_df["Qty"] = pd.to_numeric(col_df["No. of Nozzle"], errors="coerce").fillna(1)

    for _, r in col_df.iterrows():
        sz = float(r["Size_Inch"])
        qty = int(r["Qty"])
        bolts = 24 if sz <= 24 else (44 if sz <= 48 else 72)
        scope_items.append({
            "Scope_Category": "Fractionation Columns",
            "Sub_Area": "Tower Internals & Manways",
            "Size_Inch": sz,
            "Rating_Class": "300#",
            "Joint_Count": qty,
            "Bolt_Count": qty * bolts
        })

    # Allied Piping Systems
    allied_df = pd.read_excel(allied_file, sheet_name="Torquing", skiprows=2)
    allied_df.columns = [
        "Area", "System_No", "Flange_Size", "Bolt_Size",
        "Bolts_150", "Joints_150", "Bolts_300", "Joints_300",
        "Bolts_600", "Joints_600", "Total_Bolts", "Total_Joints"
    ]
    allied_df = allied_df[
        allied_df["System_No"].notna() & (~allied_df["Area"].astype(str).str.contains("Total", case=False, na=False))
    ].copy()
    allied_df["Area"] = allied_df["Area"].ffill()
    allied_df["Size_Inch"] = allied_df["Flange_Size"].astype(str).str.extract(r"(\d+)")[0].astype(float)

    for _, r in allied_df.iterrows():
        sz = float(r["Size_Inch"]) if pd.notna(r["Size_Inch"]) else 6.0
        sub = f"Allied Zone-{str(r['Area']).strip()}"
        for rt_str, j_col, b_col in [("150#", "Joints_150", "Bolts_150"), ("300#", "Joints_300", "Bolts_300"), ("600#", "Joints_600", "Bolts_600")]:
            j_cnt = pd.to_numeric(r[j_col], errors="coerce")
            b_cnt = pd.to_numeric(r[b_col], errors="coerce")
            if pd.notna(j_cnt) and j_cnt > 0:
                scope_items.append({
                    "Scope_Category": "Allied Piping Systems",
                    "Sub_Area": sub,
                    "Size_Inch": sz,
                    "Rating_Class": rt_str,
                    "Joint_Count": int(j_cnt),
                    "Bolt_Count": int(b_cnt) if pd.notna(b_cnt) else int(j_cnt * 12)
                })

    df_scope = pd.DataFrame(scope_items)
    rating_mult = {"150#": 1.0, "300#": 1.35, "600#": 1.8}
    df_scope["Complexity_Multiplier"] = df_scope["Rating_Class"].map(rating_mult).fillna(1.2)
    df_scope["Normalized_Joint_Equiv"] = np.round(
        (df_scope["Size_Inch"] / 4.0) * df_scope["Complexity_Multiplier"] * df_scope["Joint_Count"], 1
    )
    return df_scope

# ==============================================================================
# 5. MAIN EXECUTION
# ==============================================================================
if __name__ == "__main__":
    df_dpr = parse_daily_dpr(DPR_FILE)
    df_summary = build_unit_forecast(df_dpr)
    df_scope = build_bolt_scope(EQUIP_FILE, ALLIED_FILE)

    df_dpr.to_csv("pbi_1_daily_torquing_dpr.csv", index=False)
    df_summary.to_csv("pbi_2_unit_forecast_summary.csv", index=False)
    df_scope.to_csv("pbi_3_equipment_bolt_scope.csv", index=False)

    print("ETL pipeline executed successfully. Exported 3 anonymized Power BI datasets.")
