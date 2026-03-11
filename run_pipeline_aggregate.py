# core/run_pipeline.py
# It contains the orchestration logic (e.g., run_data_pipeline()) — loading data, validating it, processing, scoring, saving results.
# It’s pure Python code — no UI, just backend processing.
# What the Streamlit app does:
# Streamlit manages the user interface: upload files, buttons, display results, progress bars.
# When the user triggers an action (like clicking “Run Pipeline”), Streamlit calls the pipeline function.
# Streamlit can show intermediate status, catch errors, and display outputs.


#from core.data_processing.structured_data_metrics import completeness
import os
from pathlib import Path
from core.merge_by_study import *

if __name__ == "__main__":
    for itm_tmp in [("KidsFirst", "phs002174"), ("KidsFirst", "phs002162"), ("CCDI", "phs003161"), ("CCDI", "phs002431"), ("TARGET", "phs000465"), ("TARGET", "phs000468")]:
        data_set = itm_tmp[0]
        study_id = itm_tmp[1]

        if study_id == "phs000465":
            project_id = "TARGET-AML"
        if study_id == "phs000468":
            project_id = "TARGET-OS"
        
        current_file = Path(__file__).resolve()
        project_root = current_file.parent
        raw_files_path = os.path.join(project_root, "data", "raw", data_set)
        
        
        file_list = [f for f in os.listdir(raw_files_path) if os.path.isfile(os.path.join(raw_files_path, f))]
        if data_set == "KidsFirst":
            clinical_file = os.path.join(raw_files_path, locate_file([study_id, 'clinicalData'], file_list))
            biospecimen_file = os.path.join(raw_files_path, locate_file([study_id, 'biospecimenData'], file_list))
            manifest_file = os.path.join(raw_files_path, locate_file([study_id, 'manifest'], file_list))
            out_merged_file = os.path.join(project_root, "data", "processed", "merged", data_set, study_id+"_merged.tsv")
            merge_kf(clinical_file, biospecimen_file, manifest_file, out_merged_file)
        elif data_set == "CCDI":
            clinical_file = os.path.join(raw_files_path, locate_file(['Participants'], file_list))
            biospecimen_file = os.path.join(raw_files_path, locate_file(['Samples'], file_list))
            manifest_file = os.path.join(raw_files_path, locate_file([study_id, 'Files'], file_list))
            out_merged_file = os.path.join(project_root, "data", "processed", "merged", data_set, study_id+"_merged.tsv")
            merge_ccdi(study_id, clinical_file, biospecimen_file, manifest_file, out_merged_file)
        else:
            clinical_file = os.path.join(raw_files_path, locate_file(['clinical'], file_list))
            biospecimen_file = os.path.join(raw_files_path, locate_file(['sample.tsv'], file_list))
            manifest_file = os.path.join(raw_files_path, locate_file(['gdc_sample_sheet'], file_list))
            out_merged_file = os.path.join(project_root, "data", "processed", "merged", data_set, study_id+"_merged.tsv")
            merge_target(project_id, clinical_file, biospecimen_file, manifest_file, out_merged_file)
        print("Dataset %s in %s is aggregated."%(study_id, data_set))