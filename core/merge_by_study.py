import os
import sys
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

def locate_file(str_list, file_list):
    file_found = ''
    for item in file_list:
        if all(elem in item for elem in str_list):
            file_found = item
            break
    return file_found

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

def df_to_dict_general(df, key_value):
    data_dict = {}
    for _, row in df.iterrows():
        # Convert row to a Python dict once
        row_dict = row.to_dict()
        # Check if ALL column values are "" (empty string)
        if all((v == "" or v is None) for v in row_dict.values()):
            continue  # skip this row entirely
        # Build composite key
        #key = tuple(row[col] for col in key_cols)
        #key = key_cols[0]
        key = row[key_value]
        # Add row to dictionary
        data_dict[key] = row_dict
    return data_dict

def df_to_dic_kf_file(df, key_value):
    data_dict = {}
    newkey_list = ["Experimental Strategy", "Study Nmae"]
    for _, row in df.iterrows():
        sample_id_list = [item.strip() for item in row[key_value].split(",")]
        expriment_strategy = list(set([item.strip() for item in row["Experimental Strategy"].split(",")]))[0]
        key1 = ":".join([row["Data Category"], row["Data Type"], row["File Format"]])
        for item in [key1+"|"+item for item in ["Access URL", "File ID", "File Name", "File Size", "Hash"]]:
            if item not in newkey_list:
                newkey_list.append(item)
        filtered = row[row.index.isin(["Access URL", "File ID", "File Name", "File Size", "Hash"])]
        filtered_dict = filtered.to_dict()
        for sample in sample_id_list:
            if sample not in data_dict.keys():
                data_dict.update({sample:{}})
            data_dict[sample][key1] = filtered_dict
            data_dict[sample]["Experimental Strategy"] = expriment_strategy
            data_dict[sample]["Study Nmae"] = row["Study Name"]
    return (data_dict, newkey_list)


def merge_dicts_outer(dicts):
    all_keys = set.union(*(set(d.keys()) for d in dicts))
    merged = {}

    for key in all_keys:
        merged[key] = {}
        for d in dicts:
            if key in d:
                merged[key].update(d[key])
    return merged

def load_excel_clean(path):
    # read all sheets
    raw = pd.read_excel(
        path,
        sheet_name=None,        # load all worksheets
        dtype=str,              # force all non‑missing values to string
        keep_default_na=False,  # do NOT auto-convert to NaN
        na_values=NA_VALUES     # your custom NA markers
    )
    # raw is a dict: {sheet_name: DataFrame}
    for key in raw.keys():
        # Deduplicate rows
        df_new = raw[key].drop_duplicates().reset_index(drop=True)
        raw[key] = df_new
    return raw

def merge_kf(clinical_file, biospecimen_file, file_manifest_file, outf_merged):
    clinical_df_dic = load_excel_clean(clinical_file)
    biospecimen_df_dic = load_excel_clean(biospecimen_file)
    file_manifest_df = load_csv_clean(file_manifest_file, ["Sample ID"], "\t")

    clinical_columns = []
    for entity in ["Participants", "Phenotypes", "Diagnoses", "Family Relationship"]:
        df_tmp = clinical_df_dic[entity]
        for item in df_tmp.columns.tolist():
            if item not in clinical_columns:
                clinical_columns.append(item)
    
    merged_clinical_dic = merge_dicts_outer([df_to_dict_general(clinical_df_dic["Participants"], "Participant ID"),
                                df_to_dict_general(clinical_df_dic["Phenotypes"], "Participant ID"),
                                df_to_dict_general(clinical_df_dic["Diagnoses"], "Participant ID"),
                                df_to_dict_general(clinical_df_dic["Family Relationship"], "Participant ID")
                                ])
    
    biospecimen_df = biospecimen_df_dic["Biospecimens"]
    sample_id_list = biospecimen_df["Sample ID"].drop_duplicates().tolist()
    
    biospecimen_columns = biospecimen_df.columns.tolist()
    biospecimen_columns.remove("Participant ID")
    biospecimen_columns.remove("Sample ID")
    biospecimen_dic = df_to_dict_general(biospecimen_df, "Sample ID")
    
    # For Data Type in file_manifest_df, replace NaN with a string "Other"
    file_manifest_df["Data Type"] = file_manifest_df["Data Type"].fillna("Other")
    file_dic, file_columns = df_to_dic_kf_file(file_manifest_df, "Sample ID")
    out_columns = ["Sample ID"]+clinical_columns+biospecimen_columns+file_columns
    with open(outf_merged, "w") as outf:
        outf.write("\t".join(out_columns)+"\n")
        for sample in sample_id_list:
            row_values = [sample]
            participant_id = biospecimen_dic[sample]["Participant ID"]
            for tmp in clinical_columns:
                try:
                    value = merged_clinical_dic[participant_id][tmp]
                except KeyError:
                    value = ""
                row_values.append(value)
            for tmp in biospecimen_columns:
                try:
                    value = biospecimen_dic[sample][tmp]
                except KeyError:
                    value = ""
                row_values.append(value)
            for tmp in file_columns:
                if tmp in ["Experimental Strategy", "Study Nmae"]:
                    try:
                        value = file_dic[sample][tmp]
                    except KeyError:
                        value = ""
                else:
                    # Genomics:Genome Aligned Reads:cram.crai|File Size'
                    v1 = tmp.split("|")[0]
                    v2 = tmp.split("|")[1]
                    try:
                        value = file_dic[sample][v1][v2]
                    except KeyError:
                        value = ""
                row_values.append(value)
            new_list = ["" if pd.isna(x) else x for x in row_values]
            try:
                outf.write("\t".join(new_list)+"\n")
            except TypeError:
                print(new_list)
                sys.exst(1)

def load_ccdi_csv_clean(path, study_id, key_cols, sep):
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
    df = df[df["Study ID"] == study_id]
    # Drop rows with missing key columns
    mask = df[key_cols].notna().all(axis=1)
    df = df[mask].copy()
    # Deduplicate rows and then reset the row index
    df = df.drop_duplicates().reset_index(drop=True)
    return df

def df_to_dic_ccdi_file(df, key_value):
    data_dict = {}
    newkey_list = []
    for _, row in df.iterrows():
        sample_id_list = [item.strip() for item in row[key_value].split(",")]
        cols = ["Library Source Molecule", "Data Category", "Library Strategy", "File Type"]
        key1 = ":".join("" if pd.isna(row[c]) else str(row[c]) for c in cols)
        #key1 = ":".join([row["Library Source Molecule"], row["Data Category"], row["Library Strategy"], row["File Type"]])
        list_tmp = ["File Name", "File Description", "File Size", "File Access", "GUID", "MD5sum", "Library Selection", "Library Source Molecule", "File Mapping"]
        for sample in sample_id_list:
            if sample not in data_dict.keys():
                data_dict.update({sample:{}})
            if key1 not in data_dict[sample].keys():
                data_dict[sample].update({key1:{"File Name":[], "File Description":[],
                                          "File Size":[], "File Access":[],
                                          "GUID":[], "MD5sum":[],
                                          "Library Selection":[], "Library Source Molecule":[],
                                          "File Mapping":[]}})
            for item in list_tmp:
                newkey = key1+"|"+item
                if newkey not in newkey_list:
                    newkey_list.append(newkey)
                if pd.isna(row[item]):
                    value = ""
                else:
                    value = str(row[item])
                data_dict[sample][key1][item].append(value)
    return (data_dict, newkey_list)


def merge_ccdi(study_id, clinical_file, biospecimen_file, manifest_file, out_merged_file):
    clinical_df = load_ccdi_csv_clean(clinical_file, study_id, ["Participant ID"], ",")
    biospecimen_df = load_ccdi_csv_clean(biospecimen_file, study_id, ["Participant ID", "Sample ID"], ",")
    file_manifest_df = load_ccdi_csv_clean(manifest_file, study_id, ["Sample ID"], ",")
    #rename Diagnosis Category into Participant:Diagnosis Category in clinical_df and Diagnosis Category into Sample:Diagnosis Category
    clinical_df = clinical_df.rename(columns={"Diagnosis Category": "Participant:Diagnosis Category"})
    biospecimen_df = biospecimen_df.rename(columns={"Diagnosis Category": "Sample:Diagnosis Category"})
    
    clinical_dic = df_to_dict_general(clinical_df, "Participant ID")
    biospecimen_dic = df_to_dict_general(biospecimen_df, "Sample ID")
    sample_id_list = biospecimen_df["Sample ID"].drop_duplicates().tolist()
    clinical_columns = clinical_df.columns.tolist()
    biospecimen_columns = biospecimen_df.columns.tolist()
    
    biospecimen_columns.remove("Participant ID")
    biospecimen_columns.remove("Sample ID")
    biospecimen_columns.remove("Study ID")

    file_manifest_df = file_manifest_df.drop(columns=["Participant ID"])
    file_dic, file_columns = df_to_dic_ccdi_file(file_manifest_df, "Sample ID")
    
    out_columns = ["Sample ID"]+clinical_columns+biospecimen_columns+file_columns

    with open(out_merged_file, "w") as outf:
        outf.write("\t".join(out_columns)+"\n")
        for sample in sample_id_list:
            row_values = [sample]
            participant_id = biospecimen_dic[sample]["Participant ID"]
            for tmp in clinical_columns:
                try:
                    value = clinical_dic[participant_id][tmp]
                except KeyError:
                    value = ""
                row_values.append(value)
            for tmp in biospecimen_columns:
                try:
                    value = biospecimen_dic[sample][tmp]
                except KeyError:
                    value = ""
                row_values.append(value)
            for tmp in file_columns:
                v1 = tmp.split("|")[0]
                v2 = tmp.split("|")[1]
                try:
                    value = "|".join(file_dic[sample][v1][v2])
                except KeyError:
                    value = ""
                row_values.append(value)
            new_list = ["" if pd.isna(x) else x for x in row_values]
            try:
                outf.write("\t".join(new_list)+"\n")
            except TypeError:
                print(new_list)
                sys.exit(1)

def merge_cells(series):
    series = series.fillna("")
    if series.nunique() == 1:
        return series.iloc[0]
    else:
        return "|".join(series.astype(str))

def consolidate_df(df_input, index):
    #unique_ids = df_input[index].unique().tolist()
    #result = df.groupby("col1", as_index=False).agg(merge_values)
    df_output = df_input.groupby(index, as_index=False, sort=False).agg(merge_cells).copy()
    df_output = df_output.copy()  # defragment
    return df_output

def load_target_csv_clean(path, project_id, key_cols, sep):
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
    df = df[df["Project ID"] == project_id]
    # Drop rows with missing key columns
    mask = df[key_cols].notna().all(axis=1)
    df = df[mask].copy()
    # Deduplicate rows and then reset the row index
    df = df.drop_duplicates().reset_index(drop=True)
    return df

def df_to_dic_target_file(df, key_value):
    data_dict = {}
    newkey_list = []
    for _, row in df.iterrows():
        sample_id_list = [item.strip() for item in row[key_value].split(",")]
        cols = ["Data Category", "Data Type"]
        key1 = ":".join("" if pd.isna(row[c]) else str(row[c]) for c in cols)
        #key1 = ":".join([row["Library Source Molecule"], row["Data Category"], row["Library Strategy"], row["File Type"]])
        list_tmp = ["File Name", "File ID"]
        for sample in sample_id_list:
            if sample not in data_dict.keys():
                data_dict.update({sample:{}})
            if key1 not in data_dict[sample].keys():
                data_dict[sample].update({key1:{"File Name":[], "File ID":[]}})
            for item in list_tmp:
                newkey = key1+"|"+item
                if newkey not in newkey_list:
                    newkey_list.append(newkey)
                if pd.isna(row[item]):
                    value = ""
                else:
                    value = str(row[item])
                data_dict[sample][key1][item].append(value)
    return (data_dict, newkey_list)

def merge_target(project_id, clinical_file, biospecimen_file, manifest_file, out_merged_file):
    clinical_df = load_csv_clean(clinical_file, ["cases.submitter_id"], "\t")
    clinical_df = clinical_df[clinical_df["project.project_id"] == project_id]
    clinical_columns = clinical_df.columns.tolist()
    clinical_columns.remove("cases.submitter_id")
    clinical_columns.insert(0, "cases.submitter_id")
    clinical_df = consolidate_df(clinical_df, "cases.submitter_id")
    clinical_dic = df_to_dict_general(clinical_df, "cases.submitter_id")

    biospecimen_df = load_csv_clean(biospecimen_file, ["samples.submitter_id"], "\t")
    biospecimen_df = biospecimen_df[biospecimen_df["project.project_id"] == project_id]
    sample_id_list = biospecimen_df["samples.submitter_id"].drop_duplicates().tolist()
    biospecimen_columns = biospecimen_df.columns.tolist()
    biospecimen_columns.remove("project.project_id")
    biospecimen_columns.remove("cases.case_id")
    biospecimen_columns.remove("cases.submitter_id")
    biospecimen_columns.remove("samples.submitter_id")
    biospecimen_columns.insert(0, "samples.submitter_id")
    
    biospecimen_dic = df_to_dict_general(biospecimen_df, "samples.submitter_id")
    
    file_manifest_df = load_target_csv_clean(manifest_file, project_id, ["Sample ID"], "\t")
    file_manifest_df.drop(columns=["Project ID", "Case ID", "Tissue Type", "Tumor Descriptor", "Specimen Type", "Preservation Method"], inplace=True)
    file_dic, file_columns = df_to_dic_target_file(file_manifest_df, "Sample ID")
    
    out_columns = biospecimen_columns+clinical_columns+file_columns
    with open(out_merged_file, "w") as outf:
        outf.write("\t".join(out_columns)+"\n")
        for sample in sample_id_list:
            row_values = []
            participant_id = biospecimen_dic[sample]["cases.submitter_id"]
            for tmp in biospecimen_columns:
                try:
                    value = biospecimen_dic[sample][tmp]
                except KeyError:
                    value = ""
                row_values.append(value)
            for tmp in clinical_columns:
                try:
                    value = clinical_dic[participant_id][tmp]
                except KeyError:
                    value = ""
                row_values.append(value)
            for tmp in file_columns:
                v1 = tmp.split("|")[0]
                v2 = tmp.split("|")[1]
                try:
                    value = "|".join(file_dic[sample][v1][v2])
                except KeyError:
                    value = ""
                row_values.append(value)
            new_list = ["" if pd.isna(x) else x for x in row_values]
            try:
                outf.write("\t".join(new_list)+"\n")
            except TypeError:
                print(new_list)
                sys.exit(1)