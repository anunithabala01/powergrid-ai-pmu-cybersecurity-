import pandas as pd
import numpy as np
from pathlib import Path
from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.comments import Comment

# ============================================================
# PMU CYBERATTACK SIMULATION
# Outputs: FDI file, TSA file, and a four-sheet combined workbook.
# ============================================================

folder = Path(__file__).resolve().parent
input_file = folder / "Simulated_PMU_Data.xlsx"
if not input_file.exists():
    raise FileNotFoundError("Place Simulated_PMU_Data.xlsx in the same folder as this script.")

# Reproducible random values: each run with the same input gives the same attacks.
RANDOM_SEED = 20261129
rng = np.random.default_rng(RANDOM_SEED)

ATTACK_FRACTION = 0.20
ATTACK_START = 200

# Variable synthetic attack ranges (not real-world attack thresholds).
VOLTAGE_MIN, VOLTAGE_MAX = 0.03, 0.08       # +3% to +8%
CURRENT_MIN, CURRENT_MAX = 0.05, 0.15       # +5% to +15%
FREQUENCY_MIN, FREQUENCY_MAX = 0.10, 0.50   # +0.10 to +0.50 Hz
TSA_OFFSET_MIN, TSA_OFFSET_MAX = 0.20, 0.80 # seconds

# 1. LOAD ORIGINAL PMU DATA
data = pd.read_excel(input_file)
required = [
    "Timestamp", "Voltage_A_V", "Voltage_B_V", "Voltage_C_V",
    "Current_A_A", "Current_B_A", "Current_C_A", "Frequency_Hz",
    "Active_Power_W", "Reactive_Power_VAR"
]
missing = [c for c in required if c not in data.columns]
if missing:
    raise ValueError("Missing required columns: " + ", ".join(missing))

data["Timestamp_Original"] = pd.to_datetime(data["Timestamp"])
data["Timestamp_Observed"] = data["Timestamp_Original"].copy()
original = data.copy()

total_records = len(data)
attack_count = int(total_records * ATTACK_FRACTION)
attack_end = min(ATTACK_START + attack_count, total_records)
if ATTACK_START >= total_records or attack_end <= ATTACK_START:
    raise ValueError("Not enough records for the selected attack interval.")
attack_indices = data.index[ATTACK_START:attack_end]
n_attack = len(attack_indices)

print("Normal PMU records:", total_records)
print("Attack records per scenario:", n_attack)
print("Attack interval: index", ATTACK_START, "to", attack_end - 1)

voltage_cols = ["Voltage_A_V", "Voltage_B_V", "Voltage_C_V"]
current_cols = ["Current_A_A", "Current_B_A", "Current_C_A"]

# 2. GENERATE FDI WITH DIFFERENT ATTACK INTENSITIES PER RECORD
fdi = original.copy()
v_pct = rng.uniform(VOLTAGE_MIN, VOLTAGE_MAX, n_attack)
i_pct = rng.uniform(CURRENT_MIN, CURRENT_MAX, n_attack)
f_delta = rng.uniform(FREQUENCY_MIN, FREQUENCY_MAX, n_attack)

for j, idx in enumerate(attack_indices):
    v_factor = 1 + v_pct[j]
    i_factor = 1 + i_pct[j]

    for col in voltage_cols:
        fdi.at[idx, col] = original.at[idx, col] * v_factor
    for col in current_cols:
        fdi.at[idx, col] = original.at[idx, col] * i_factor

    fdi.at[idx, "Frequency_Hz"] = original.at[idx, "Frequency_Hz"] + f_delta[j]

    # Simplified constant-power-factor assumption: P and Q scale with V*I.
    p_q_factor = v_factor * i_factor
    fdi.at[idx, "Active_Power_W"] = original.at[idx, "Active_Power_W"] * p_q_factor
    fdi.at[idx, "Reactive_Power_VAR"] = original.at[idx, "Reactive_Power_VAR"] * p_q_factor

fdi["Attack_Type"] = "Normal"
fdi["Attack_Active"] = 0
fdi.loc[attack_indices, "Attack_Type"] = "FDI"
fdi.loc[attack_indices, "Attack_Active"] = 1
fdi_file = folder / "PMU_FDI_Attack_Data.xlsx"
fdi.to_excel(fdi_file, index=False)


# 3. GENERATE TSA WITH VARYING TIMESTAMP OFFSETS

tsa = original.copy()

# Keep timestamp precision consistent with the source data.
tsa["Timestamp_Original"] = pd.to_datetime(
    tsa["Timestamp_Original"]
).astype("datetime64[us]")

tsa["Timestamp_Observed"] = tsa["Timestamp_Original"].copy()

# Generate different time offsets between 0.20 and 0.80 seconds.
tsa_offsets = np.linspace(
    TSA_OFFSET_MIN,
    TSA_OFFSET_MAX,
    n_attack
)

# Calculate all attacked timestamps together.
attacked_times = (
    tsa.loc[attack_indices, "Timestamp_Original"].reset_index(drop=True)
    + pd.to_timedelta(tsa_offsets, unit="s")
)

# Convert timestamps to microsecond precision before assignment.
attacked_times = attacked_times.astype("datetime64[us]")

tsa.loc[attack_indices, "Timestamp_Observed"] = attacked_times.to_numpy()

# Set observed timestamps as the main timestamp.
tsa["Timestamp"] = tsa["Timestamp_Observed"]

tsa["Attack_Type"] = "Normal"
tsa["Attack_Active"] = 0

tsa.loc[attack_indices, "Attack_Type"] = "TSA"
tsa.loc[attack_indices, "Attack_Active"] = 1

tsa_file = folder / "PMU_TSA_Attack_Data.xlsx"
tsa.to_excel(tsa_file, index=False)

print("\nTSA ATTACK GENERATED")
print("Timestamp offset: 0.20 to 0.80 seconds")
print("Electrical measurements remain unchanged.")


# 4. CREATE THE 600-ROW COMBINED DATASET
normal = original.iloc[:360].copy()
normal["Attack_Type"] = "Normal"
normal["Attack_Active"] = 0
normal["Timestamp_Observed"] = normal["Timestamp_Original"]

fdi_selected = fdi.loc[attack_indices].copy()
fdi_selected["Timestamp_Observed"] = fdi_selected["Timestamp_Original"]
fdi_selected["Timestamp"] = fdi_selected["Timestamp_Original"]

tsa_selected = tsa.loc[attack_indices].copy()

combined = pd.concat([normal, fdi_selected, tsa_selected], ignore_index=True)
combined["Timestamp"] = combined["Timestamp_Observed"]

# 5. CREATE FDI COMPARISON: ORIGINAL VS ATTACKED
fdi_rows = []
for j, idx in enumerate(attack_indices):
    before, after = original.loc[idx], fdi.loc[idx]
    row = {
        "Source_Record_Index": int(idx),
        "Source_Timestamp": before["Timestamp_Original"],
        "Attack_Type": "FDI",
        "Voltage_Attack_Percent": v_pct[j] * 100,
        "Current_Attack_Percent": i_pct[j] * 100,
        "Frequency_Increase_Hz": f_delta[j],
    }

    # Per-phase original, attacked, absolute change and percentage change.
    for col in voltage_cols + current_cols:
        old, new = float(before[col]), float(after[col])
        row[col + "_Original"] = old
        row[col + "_Attacked"] = new
        row[col + "_Change"] = new - old
        row[col + "_Change_Percent"] = (new - old) / old * 100 if old else np.nan

    # "Overall" means arithmetic mean of the three phase channels.
    # It is not the sum and not a separately measured line-to-line quantity.
    for label, cols in [("Overall_Voltage", voltage_cols), ("Overall_Current", current_cols)]:
        old_mean = np.mean([float(before[c]) for c in cols])
        new_mean = np.mean([float(after[c]) for c in cols])
        row[label + "_Original"] = old_mean
        row[label + "_Attacked"] = new_mean
        row[label + "_Change"] = new_mean - old_mean
        row[label + "_Change_Percent"] = (
            (new_mean - old_mean) / old_mean * 100 if old_mean else np.nan
        )

    old_f, new_f = float(before["Frequency_Hz"]), float(after["Frequency_Hz"])
    row["Frequency_Original_Hz"] = old_f
    row["Frequency_Attacked_Hz"] = new_f
    row["Frequency_Change_Hz"] = new_f - old_f

    for col in ["Active_Power_W", "Reactive_Power_VAR"]:
        old, new = float(before[col]), float(after[col])
        row[col + "_Original"] = old
        row[col + "_Attacked"] = new
        row[col + "_Change"] = new - old
        row[col + "_Change_Percent"] = (new - old) / old * 100 if old else np.nan

    fdi_rows.append(row)

fdi_comparison = pd.DataFrame(fdi_rows)
front = [
    "Source_Record_Index", "Source_Timestamp", "Attack_Type",
    "Overall_Voltage_Original", "Overall_Voltage_Attacked",
    "Overall_Voltage_Change", "Overall_Voltage_Change_Percent",
    "Overall_Current_Original", "Overall_Current_Attacked",
    "Overall_Current_Change", "Overall_Current_Change_Percent",
    "Voltage_Attack_Percent", "Current_Attack_Percent", "Frequency_Increase_Hz"
]
fdi_comparison = fdi_comparison[front + [c for c in fdi_comparison.columns if c not in front]]

# 6. CREATE TSA COMPARISON
tsa_rows = []
for j, idx in enumerate(attack_indices):
    before, after = original.loc[idx], tsa.loc[idx]
    row = {
        "Source_Record_Index": int(idx),
        "Original_Timestamp": before["Timestamp_Original"],
        "Observed_Timestamp": after["Timestamp_Observed"],
        "Time_Offset_Seconds": float(tsa_offsets[j]),
        "Attack_Type": "TSA",
    }
    for col in voltage_cols + current_cols + [
        "Frequency_Hz", "Active_Power_W", "Reactive_Power_VAR"
    ]:
        old, new = float(before[col]), float(after[col])
        row[col + "_Original"] = old
        row[col + "_During_TSA"] = new
        row[col + "_Change"] = new - old
    tsa_rows.append(row)
tsa_comparison = pd.DataFrame(tsa_rows)

# 7. ATTACK SUMMARY
summary = pd.DataFrame([
    ["Total combined records", len(combined), "Normal + FDI + TSA"],
    ["Normal records", int((combined["Attack_Type"] == "Normal").sum()), "No simulated attack"],
    ["FDI records", int((combined["Attack_Type"] == "FDI").sum()), "Electrical readings manipulated"],
    ["TSA records", int((combined["Attack_Type"] == "TSA").sum()), "Observed timestamps shifted"],
    ["FDI voltage manipulation", "3% to 8%", "Varies by FDI record"],
    ["FDI current manipulation", "5% to 15%", "Varies by FDI record"],
    ["FDI frequency manipulation", "+0.10 to +0.50 Hz", "Varies by FDI record"],
    ["TSA time offset", "0.20 to 0.80 seconds", "Varies across TSA records"],
    ["Power calculation", "P and Q scaled by V factor x I factor", "Assumes constant power factor"],
    ["Overall voltage/current", "Mean of A, B and C phase channels", "Aggregate average, not phase sum"],
    ["Random seed", RANDOM_SEED, "Makes this simulation run reproducible"],
], columns=["Item", "Value", "Explanation"])

# 8. EXPORT WORKBOOK; COMBINED_DATA IS THE FIRST SHEET
combined_file = folder / "Combined_PMU_Cybersecurity_Data.xlsx"
with pd.ExcelWriter(
    combined_file, engine="openpyxl",
    datetime_format="yyyy-mm-dd hh:mm:ss.000"
) as writer:
    combined.to_excel(writer, sheet_name="Combined_Data", index=False)
    fdi_comparison.to_excel(writer, sheet_name="FDI_Comparison", index=False)
    tsa_comparison.to_excel(writer, sheet_name="TSA_Comparison", index=False)
    summary.to_excel(writer, sheet_name="Attack_Summary", index=False)

# 9. FORMAT THE WORKBOOK FOR PRESENTATION
wb = load_workbook(combined_file)
navy, white = "17365D", "FFFFFF"
yellow, pale_yellow = "FFF2CC", "FFF8E7"
orange, green = "C65911", "548235"
thin = Side(style="thin", color="D9E1F2")

for ws in wb.worksheets:
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    ws.sheet_view.showGridLines = False
    ws.row_dimensions[1].height = 36
    for cell in ws[1]:
        cell.fill = PatternFill("solid", fgColor=navy)
        cell.font = Font(color=white, bold=True, size=10)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.border = Border(bottom=thin)
            cell.alignment = Alignment(vertical="center")
            if hasattr(cell.value, "strftime"):
                cell.number_format = "yyyy-mm-dd hh:mm:ss.000"
    for cells in ws.columns:
        letter = get_column_letter(cells[0].column)
        sample = cells[:min(ws.max_row, 100)]
        width = max((len(str(c.value)) if c.value is not None else 0) for c in sample)
        ws.column_dimensions[letter].width = min(max(width + 2, 13), 25)

# FDI: distinguish overall voltage, phase voltages, and overall current.
ws = wb["FDI_Comparison"]
ws.freeze_panes = "D2"
headers = {cell.value: cell.column for cell in ws[1]}
for name, col in headers.items():
    if str(name).startswith("Overall_Voltage"):
        ws.cell(1, col).fill = PatternFill("solid", fgColor=orange)
        ws.cell(1, col).font = Font(color=white, bold=True)
        for r in range(2, ws.max_row + 1):
            ws.cell(r, col).fill = PatternFill("solid", fgColor=yellow)
            ws.cell(r, col).font = Font(bold=True, color="7F6000")
            ws.cell(r, col).number_format = "0.000"
    elif str(name).startswith("Voltage_"):
        ws.cell(1, col).fill = PatternFill("solid", fgColor="BF9000")
        ws.cell(1, col).font = Font(color=white, bold=True)
        for r in range(2, ws.max_row + 1):
            ws.cell(r, col).fill = PatternFill("solid", fgColor=pale_yellow)
            ws.cell(r, col).number_format = "0.000"
    elif str(name).startswith("Overall_Current"):
        ws.cell(1, col).fill = PatternFill("solid", fgColor=green)
        ws.cell(1, col).font = Font(color=white, bold=True)

if "Overall_Voltage_Original" in headers:
    ws.cell(1, headers["Overall_Voltage_Original"]).comment = Comment(
        "Overall voltage is the arithmetic mean of the phase A, B and C voltage channels. "
        "It is not their sum or a separately measured line-to-line voltage.", "Project note"
    )
if "Overall_Current_Original" in headers:
    ws.cell(1, headers["Overall_Current_Original"]).comment = Comment(
        "Overall current is the arithmetic mean of phase A, B and C current channels.",
        "Project note"
    )

# TSA: highlight the manipulated time offset.
ws = wb["TSA_Comparison"]
headers = {cell.value: cell.column for cell in ws[1]}
if "Time_Offset_Seconds" in headers:
    col = headers["Time_Offset_Seconds"]
    ws.cell(1, col).fill = PatternFill("solid", fgColor=orange)
    ws.cell(1, col).font = Font(color=white, bold=True)
    for r in range(2, ws.max_row + 1):
        ws.cell(r, col).fill = PatternFill("solid", fgColor=yellow)
        ws.cell(r, col).number_format = "0.000"

wb.save(combined_file)

# 10. VERIFY AND PRINT RESULTS
print("\\n======================================")
print("PMU CYBERATTACK SIMULATION COMPLETED")
print("======================================")
print("\\nFDI records:")
print(fdi["Attack_Type"].value_counts())
print("\\nTSA records:")
print(tsa["Attack_Type"].value_counts())
print("\\nCombined records:")
print(combined["Attack_Type"].value_counts())
print("\\nTotal combined records:", len(combined))
print("FDI comparison rows:", len(fdi_comparison))
print("TSA comparison rows:", len(tsa_comparison))
print("\\nGenerated files:")
print(fdi_file.name)
print(tsa_file.name)
print(combined_file.name)
print("\\nWorkbook sheets: Combined_Data, FDI_Comparison, TSA_Comparison, Attack_Summary")
print("Close the Excel workbook before running this script.")
