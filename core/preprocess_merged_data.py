import os
import sys
import re
import pandas as pd
import numpy as np
from pathlib import Path

NA_VALUES = [
    "", " ", "\t",  # empty or whitespace
    "-", "--", "---", "----",  # dash placeholders
    ".", "..", "...",  # dot placeholders
    "NA", "N/A", "n/a", "na",  # common missing markers
    "NULL", "Null", "null",  # database nulls
    "NONE", "None", "none",  # Python-like nulls
    "nan", "NaN", "NAN",  # numeric nulls
    "Inf", "-Inf", "inf", "-inf",  # invalid numeric values
    "'--", '"--',  # quoted placeholders
    "#N/A", "#NA",  # Excel errors
    "?", "??",  # ambiguous placeholders
    "<NA>", "<null>", "<missing>",  # arrow / parquet style
]

def load_csv_clean(path, key_cols, sep):
    # Converts all non‑missing values to strings.
    # It does not convert missing values to strings.
    # NA_VALUES ensures placeholders like " ", "NULL", "??", become real missing values, not literal strings
    # Missing values in NA_VALUES remain real NA values because na_values is applied before dtype conversion.
    df = pd.read_csv(
        path,
        sep=sep,
        dtype=str,              # avoid dtype warnings
        keep_default_na=False,  # do not convert to NaN
        na_values=NA_VALUES
    )
    df = df.map(lambda x: x.strip() if isinstance(x, str) else x)
    # Drop rows with missing key columns
    mask = df[key_cols].notna().all(axis=1)
    df = df[mask].copy()
    # Deduplicate rows and then reset the row index
    df = df.drop_duplicates().reset_index(drop=True)
    return df

def infer_file_col(cols):
    file_col = []
    for col in cols:
        if ":" in col:
            if "Sample:" not in col and "Participant:" not in col:
                if col not in file_col:
                    file_col.append(col)
    return file_col

def infer_id_col(cols):
    file_col = []
    #ignore_list = ["Sample ID", "samples.submitter_id", "samples.tumor_code_id", "project.project_id", "cases.submitter_id", "treatments.submitter_id"]
    ignore_list = ["Sample ID", "samples.submitter_id", "samples.tumor_code_id"]
    for col in cols:
        if col.lower().endswith(" id") or col.lower().endswith("_id"):
            file_col.append(col)
    for item in ignore_list:
        if item in file_col:
            file_col.remove(item)
    return file_col


def preprocess_merged(df, key_col, study_id, data_set, completeness_output_img, prepocessed_file):
    print("The raw merged file of %s in %s has: %d samples and %d columns"%(study_id, data_set, df.shape[0], df.shape[1]))
    sample_list = list(dict.fromkeys(df[key_col].tolist()))
    file_cols = infer_file_col(df.columns.tolist())
    non_file_cols = [item for item in df.columns.tolist() if item not in file_cols]
    id_col_to_remove = infer_id_col(non_file_cols)
    #for item in id_col_to_remove:
    #    print(item)
    
    #for item in file_cols:
    #    print(item)
    cols_all_nan = df.columns[df.isna().all()].tolist()
    print("There are %d columns where all values are missing which are: %s"%(len(cols_all_nan), "; ".join(cols_all_nan)))

    df = df.dropna(subset=file_cols, how="all")
    sample_list2 = list(dict.fromkeys(df[key_col].tolist()))
    samples_without_file = [item for item in sample_list if item not in sample_list2]
    print("There are %d samples without files which are: %s"%(len(samples_without_file), "; ".join(samples_without_file)))
    df = df.drop(columns=cols_all_nan)
    print("After removing the samples withou files and the columns here all values are missing, there are %d samples and %d columns"%(df.shape[0],df.shape[1]))
    # Remove Id releated columns, because they are used for indexing.
    #print(id_col_to_remove)
    df = df.drop(columns=id_col_to_remove, errors='ignore')
    print("After removing the id releated columns, there are %d samples and %d columns"%(df.shape[0],df.shape[1]))
    # Remove file releated columns
    df = df.drop(columns=file_cols, errors='ignore')
    print("After removing the file releated columns, there are %d samples and %d columns"%(df.shape[0],df.shape[1]))
    df.to_csv(prepocessed_file, sep="\t", index=False)