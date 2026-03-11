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
import shutil
from core.merge_by_study import *
from core.preprocess_merged_data import *
from core.data_quality_assess import *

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
        merged_file = os.path.join(project_root, "data", "processed", "merged", data_set, study_id+"_merged.tsv")
        prepocessed_file = os.path.join(project_root, "data", "processed", "prepocessed", data_set, study_id+"_processed.tsv")
        
        if data_set in ["KidsFirst", "CCDI"]:
            key_col = "Sample ID"
        else:
            key_col = "samples.submitter_id"
            
        df = load_csv_clean(merged_file, [key_col], "\t")
        completeness_output_img = os.path.join(project_root, "reports", "readiness_scores", data_set, "completeness_"+study_id+".png")
        
        preprocess_merged(df, key_col, study_id, data_set, completeness_output_img, prepocessed_file)
        print("#################\n#################")
        data_quality_dir = os.path.join(project_root, "reports", data_set, study_id)
        path = Path(data_quality_dir)
        if path.exists():
            shutil.rmtree(path)
        path.mkdir(parents=True)
        
        if data_set == "KidsFirst":
            exclude_cols=["Sample ID"]
            label_col = "Tumor Status"
        elif data_set == "CCDI":
            exclude_cols=["Sample ID"]
            label_col = "Sample Tumor Status"
        else:
            exclude_cols=["samples.submitter_id", "samples.tumor_code_id"]
            label_col = "samples.tissue_type"
        auditor = DataQualityAuditor(
                                    file_path=prepocessed_file,
                                    output_dir=data_quality_dir,
                                    label_column=label_col,
                                    exclude_columns=exclude_cols  # ignored in all analyses
                                     )
        auditor.run_all()
        auditor.categorical_quality()
        auditor.generate_report()
