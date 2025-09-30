import os
import sqlite3
import pandas as pd

DB_PATH = os.path.join("data", "floats.db")

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS measurements (
  float_id TEXT,
  profile_date TEXT,
  n_prof INTEGER,
  depth REAL,
  temperature REAL,
  salinity REAL,
  mld REAL,
  temp_qc INTEGER,
  sal_qc INTEGER
);
CREATE INDEX IF NOT EXISTS idx_float ON measurements(float_id);
CREATE INDEX IF NOT EXISTS idx_date ON measurements(profile_date);
"""

def init_db():
    os.makedirs("data", exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    for stmt in SCHEMA_SQL.strip().split(";"):
        s = stmt.strip()
        if s:
            cur.execute(s)
    conn.commit()
    conn.close()

def load_csv(csv_path):
    df = pd.read_csv(csv_path)
    # Normalize optional columns
    if "N_PROF" in df.columns and "n_prof" not in df.columns:
        df["n_prof"] = df["N_PROF"]
    for c in ("mld","temp_qc","sal_qc"):
        if c not in df.columns:
            df[c] = None
    keep = ["float_id","profile_date","n_prof","depth","temperature","salinity","mld","temp_qc","sal_qc"]
    for c in keep:
        if c not in df.columns:
            df[c] = None
    df = df[keep]
    conn = sqlite3.connect(DB_PATH)
    df.to_sql("measurements", conn, if_exists="append", index=False)
    conn.close()

def main():
    init_db()
    in_dir = os.path.join("data","processed")
    for f in os.listdir(in_dir):
        if f.lower().endswith(".csv"):
            p = os.path.join(in_dir, f)
            print("Loading", p)
            load_csv(p)
    print("Done. DB at", DB_PATH)

if __name__ == "__main__":
    main()
