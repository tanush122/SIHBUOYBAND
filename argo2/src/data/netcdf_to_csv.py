import os
import argparse
import xarray as xr
import pandas as pd
import numpy as np

def open_argo(nc_path):
    for eng in ("scipy", "netcdf4", "h5netcdf"):
        try:
            return xr.open_dataset(
                nc_path,
                engine=eng,
                mask_and_scale=True,
                decode_times=True,
                decode_cf=True,
            )
        except Exception:
            continue
    raise ValueError(f"Could not open {nc_path} with scipy/netcdf4/h5netcdf")

def compute_mixed_layer_depth(temp, depth, threshold=0.2):
    if len(temp) == 0 or len(depth) == 0:
        return np.nan
    surface = temp[0]
    diffs = surface - temp
    idx = np.where(diffs >= threshold)[0]
    return float(depth[idx[0]]) if len(idx) > 0 else float(depth[-1])

def extract_float_id(nc_path, ds):
    """Extract float ID with bulletproof fallbacks based on actual Argo data structure"""
    float_id = ""
    
    print(f"Extracting float_id from: {os.path.basename(nc_path)}")
    
    # Method 1: PLATFORM_NUMBER variable (the standard way in Argo files)
    if 'PLATFORM_NUMBER' in ds.data_vars:
        try:
            platform_var = ds['PLATFORM_NUMBER']
            val = platform_var.values[0]  # Take first value from array
            
            # Handle different byte string formats
            if isinstance(val, (bytes, bytearray)):
                float_id = val.decode('utf-8', errors='ignore').strip()
            elif isinstance(val, np.bytes_):
                float_id = str(val, 'utf-8', errors='ignore').strip()
            else:
                float_id = str(val).strip()
            
            # Clean up common artifacts
            float_id = float_id.strip("[]'\"b ")
            
            if float_id and float_id != 'nan':
                print(f"✓ Found float_id from PLATFORM_NUMBER variable: '{float_id}'")
                return float_id
                
        except Exception as e:
            print(f"Error reading PLATFORM_NUMBER variable: {e}")
    
    # Method 2: Global attributes (backup)
    for attr_name in ("PLATFORM_NUMBER", "platform_number", "WMO_INST_TYPE"):
        if attr_name in ds.attrs:
            val = ds.attrs[attr_name]
            if val is not None:
                val_str = str(val).strip()
                if val_str and val_str != 'nan':
                    float_id = val_str
                    print(f"✓ Found float_id from global attribute {attr_name}: '{float_id}'")
                    return float_id
    
    # Method 3: Other variables (backup)
    for var_name in ("WMO_INST_TYPE", "PLATFORM_TYPE"):
        if var_name in ds.data_vars:
            try:
                var = ds[var_name]
                val = var.values[0]
                
                if isinstance(val, (bytes, bytearray)):
                    val_str = val.decode('utf-8', errors='ignore').strip()
                elif isinstance(val, np.bytes_):
                    val_str = str(val, 'utf-8', errors='ignore').strip()
                else:
                    val_str = str(val).strip()
                
                val_str = val_str.strip("[]'\"b ")
                
                if val_str and val_str != 'nan' and val_str.isdigit():
                    float_id = val_str
                    print(f"✓ Found float_id from variable {var_name}: '{float_id}'")
                    return float_id
                    
            except Exception as e:
                print(f"Error reading variable {var_name}: {e}")
    
    # Method 4: Filename extraction (guaranteed fallback)
    filename = os.path.basename(nc_path)
    name_no_ext = os.path.splitext(filename)[0]
    
    # Remove common suffixes
    for suffix in ['_prof', '_PROF', '-prof', '_Prof']:
        name_no_ext = name_no_ext.replace(suffix, '')
    
    # Look for numeric sequences
    import re
    numbers = re.findall(r'\d+', name_no_ext)
    
    for num in numbers:
        if 4 <= len(num) <= 8:
            float_id = num
            print(f"✓ Extracted float_id from filename: '{float_id}'")
            return float_id
    
    print(f"⚠ WARNING: Could not extract float_id from {nc_path}")
    return "UNKNOWN"

def process_file(nc_path, out_dir):
    print(f"\n{'='*60}")
    print(f"Processing: {os.path.basename(nc_path)}")
    print(f"{'='*60}")
    
    ds = open_argo(nc_path)
    
    # Extract float ID first
    float_id = extract_float_id(nc_path, ds)
    print(f"Final float_id: '{float_id}'")

    # Try adjusted variables first; fall back to unadjusted if needed
    temp_var = "TEMP_ADJUSTED" if "TEMP_ADJUSTED" in ds.data_vars else "TEMP"
    psal_var = "PSAL_ADJUSTED" if "PSAL_ADJUSTED" in ds.data_vars else "PSAL"
    pres_var = "PRES_ADJUSTED" if "PRES_ADJUSTED" in ds.data_vars else ("PRES" if "PRES" in ds.data_vars else None)

    print(f"Using variables: temp={temp_var}, psal={psal_var}, pres={pres_var}")

    # Build a slim dataset with only needed variables
    keep = {}
    for v in (temp_var, psal_var, pres_var):
        if v and v in ds.data_vars:
            keep[v] = ds[v]
    slim = xr.Dataset(keep)

    # Convert to DataFrame
    df = slim.to_dataframe().reset_index()
    print(f"Initial dataframe shape: {df.shape}")

    # Normalize column names
    rename_map = {temp_var: "temperature", psal_var: "salinity"}
    if pres_var:
        rename_map[pres_var] = "pressure"
    df = df.rename(columns=rename_map)

    # Estimate depth from pressure if needed
    if "pressure" in df.columns and "depth" not in df.columns:
        df["depth"] = pd.to_numeric(df["pressure"], errors="coerce")

    # Drop rows missing key measurements
    need_cols = [c for c in ("temperature", "salinity", "depth") if c in df.columns]
    if need_cols:
        df = df.dropna(subset=need_cols)
    
    print(f"After cleaning shape: {df.shape}")

    # Mixed layer depth per profile
    if "N_PROF" in df.columns and len(df):
        mld_series = (
            df.sort_values(["N_PROF", "depth"])
              .groupby("N_PROF")
              .apply(lambda g: compute_mixed_layer_depth(g["temperature"].to_numpy(),
                                                         g["depth"].to_numpy()))
        )
        df["mld"] = df["N_PROF"].map(mld_series)
    else:
        df["mld"] = compute_mixed_layer_depth(
            df.sort_values("depth")["temperature"].to_numpy(),
            df.sort_values("depth")["depth"].to_numpy()
        ) if len(df) else np.nan

    # QC flags
    df["temp_qc"] = 1
    df["sal_qc"] = 1

    # Set float_id for ALL rows
    df["float_id"] = float_id

    # Profile time (JULD)
    if "JULD" in ds:
        try:
            juld = xr.decode_cf(ds)["JULD"] if "units" in ds["JULD"].attrs else ds["JULD"]
        except Exception:
            juld = ds["JULD"]
        if "N_PROF" in getattr(juld, "dims", ()) and len(juld.dims) == 1 and "N_PROF" in df.columns:
            try:
                times = pd.to_datetime(juld.values)
            except Exception:
                times = pd.to_datetime(juld.values, errors="coerce")
            time_map = {i: (pd.to_datetime(times[i]).strftime("%Y-%m-%dT%H:%M:%SZ") if pd.notna(times[i]) else "")
                        for i in range(len(times))}
            df["profile_date"] = df["N_PROF"].map(time_map)
        else:
            if "JULD" in df.columns:
                try:
                    df["profile_date"] = pd.to_datetime(df["JULD"]).dt.strftime("%Y-%m-%dT%H:%M:%SZ")
                except Exception:
                    df["profile_date"] = pd.to_datetime(df["JULD"], errors="coerce").dt.strftime("%Y-%m-%dT%H:%M:%SZ")
            else:
                df["profile_date"] = ""
    else:
        df["profile_date"] = ""

    # Save CSV
    os.makedirs(out_dir, exist_ok=True)
    base = os.path.splitext(os.path.basename(nc_path))[0]
    out_csv = os.path.join(out_dir, f"{base}.csv")
    df.to_csv(out_csv, index=False)
    
    print(f"✓ Saved: {out_csv}")
    print(f"✓ Float ID: '{float_id}' | Rows: {len(df)} | Profiles: {df['N_PROF'].nunique() if 'N_PROF' in df.columns else 1}")
    
    # Verify the float_id was actually written
    sample_rows = df['float_id'].head(3).tolist()
    print(f"✓ Sample float_id values in CSV: {sample_rows}")

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--input-dir", required=True, help="Raw NetCDF folder")
    p.add_argument("--output-dir", required=True, help="Processed CSV folder")
    args = p.parse_args()

    print(f"Converting NetCDF files from: {args.input_dir}")
    print(f"Output CSV files to: {args.output_dir}")

    nc_files = [f for f in os.listdir(args.input_dir) if f.lower().endswith(".nc")]
    print(f"Found {len(nc_files)} NetCDF files to process")

    for f in nc_files:
        try:
            process_file(os.path.join(args.input_dir, f), args.output_dir)
        except Exception as e:
            print(f"❌ ERROR processing {f}: {e}")
            continue

    print(f"\n{'='*60}")
    print("CONVERSION COMPLETE!")
    print(f"{'='*60}")

if __name__ == "__main__":
    main()
