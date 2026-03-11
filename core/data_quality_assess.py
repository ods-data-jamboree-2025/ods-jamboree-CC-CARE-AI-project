import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
import os
from urllib.parse import quote
from datetime import datetime


class DataQualityAuditor:

    def __init__(self, file_path, output_dir="data_quality_report", sep="\t",
                 label_column=None, exclude_columns=None):

        self.file_path = file_path
        self.df = pd.read_csv(file_path, sep=sep)
        self.output_dir = output_dir
        self.label_column = label_column
        self.exclude_columns = exclude_columns if exclude_columns else []
        self.sections = []

        os.makedirs(self.output_dir, exist_ok=True)

        # remove excluded columns for analysis
        exclude_for_analysis = [c for c in self.exclude_columns if c != self.label_column]
        self.df_analysis = self.df.drop(columns=exclude_for_analysis, errors="ignore")

    # ---------------------------------------------------------
    # Utility functions
    # ---------------------------------------------------------

    def save_plot(self, fig_name):

        path = os.path.join(self.output_dir, fig_name)
        plt.tight_layout()
        plt.savefig(path)
        plt.close()

        return fig_name

    def add_section(self, title, content):

        anchor_id = quote(title.replace(" ", "_").lower())

        self.sections.append({
            "title": title,
            "content": content,
            "id": anchor_id
        })

    # ---------------------------------------------------------
    # Dataset overview
    # ---------------------------------------------------------

    def overview(self):

        summary = pd.DataFrame({
            "Metric": ["Rows", "Columns"],
            "Value": [self.df.shape[0], self.df.shape[1]]
        })

        html = summary.to_html(index=False)

        html += "<h3>Column Types</h3>"
        html += self.df.dtypes.to_frame("dtype").to_html()

        self.add_section("Dataset Overview", html)

    # ---------------------------------------------------------
    # Missing values
    # ---------------------------------------------------------

    def missing_analysis(self):

        missing = self.df_analysis.isnull().sum()
        percent = (missing / len(self.df_analysis)) * 100

        report = pd.DataFrame({
            "missing_count": missing,
            "missing_percent": percent
        }).sort_values("missing_percent", ascending=False)

        self.add_section("Missing Data Analysis", report.to_html())

    # ---------------------------------------------------------
    # Duplicate rows
    # ---------------------------------------------------------

    def duplicate_analysis(self):

        dup_count = self.df.duplicated().sum()

        summary = pd.DataFrame({
            "duplicate_rows": [dup_count]
        })

        html = summary.to_html(index=False)

        if dup_count > 0:

            html += "<h3>Sample Duplicate Rows</h3>"

            html += self.df[self.df.duplicated()].head().to_html()

        self.add_section("Duplicate Rows", html)

    # ---------------------------------------------------------
    # Numeric distributions
    # ---------------------------------------------------------

    def numeric_distributions(self):

        numeric_df = self.df_analysis.select_dtypes(include=np.number)

        html = ""

        for col in numeric_df.columns:

            plt.figure(figsize=(6, 4))

            sns.histplot(numeric_df[col], kde=True)

            plot_path = self.save_plot(f"{col}_distribution.png")

            html += f"<h3>{col}</h3>"
            html += f"<img src='{plot_path}' width='500'>"

        if html == "":
            html = "<p>No numeric columns detected.</p>"

        self.add_section("Numeric Distributions", html)

    # ---------------------------------------------------------
    # Outlier detection (IQR)
    # ---------------------------------------------------------

    def outlier_analysis(self):

        numeric_df = self.df_analysis.select_dtypes(include=np.number)

        rows = []

        for col in numeric_df.columns:

            Q1 = numeric_df[col].quantile(0.25)
            Q3 = numeric_df[col].quantile(0.75)

            IQR = Q3 - Q1

            lower = Q1 - 1.5 * IQR
            upper = Q3 + 1.5 * IQR

            outliers = numeric_df[
                (numeric_df[col] < lower) | (numeric_df[col] > upper)
            ]

            rows.append({
                "column": col,
                "outlier_count": len(outliers)
            })

        report = pd.DataFrame(rows)

        self.add_section("Outlier Detection (IQR Method)", report.to_html(index=False))

    # ---------------------------------------------------------
    # Feature cardinality (UPDATED)
    # ---------------------------------------------------------

    def cardinality(self):

        cat_cols = self.df_analysis.select_dtypes(
            include=["object", "category"]
        ).columns

        if len(cat_cols) == 0:

            self.add_section(
                "Feature Cardinality",
                "<p>No categorical columns detected.</p>"
            )

            return

        rows = []

        for col in cat_cols:

            unique_count = self.df_analysis[col].nunique(dropna=True)

            total = len(self.df_analysis[col])

            rows.append({
                "column": col,
                "unique_values": unique_count,
                "cardinality_ratio": round(unique_count / total, 4)
            })

        report = pd.DataFrame(rows).sort_values(
            "unique_values",
            ascending=False
        )

        html = "<h3>Categorical Feature Cardinality</h3>"
        html += report.to_html(index=False)

        self.add_section("Feature Cardinality", html)

    # ---------------------------------------------------------
    # Label distribution
    # ---------------------------------------------------------

    def label_analysis(self):

        if self.label_column is None:
            return

        if self.label_column not in self.df.columns:
            return

        counts = self.df[self.label_column].value_counts()

        plt.figure(figsize=(6, 4))

        sns.barplot(x=counts.index, y=counts.values)

        plot_path = self.save_plot("label_distribution.png")

        html = counts.to_frame("count").to_html()

        html += f"<img src='{plot_path}' width='500'>"

        self.add_section("Label Distribution", html)

    # ---------------------------------------------------------
    # Categorical feature quality
    # ---------------------------------------------------------

    def categorical_quality(self,
                            high_cardinality_threshold=50,
                            high_missing_threshold=0.2):

        cat_cols = self.df_analysis.select_dtypes(include="object").columns

        if len(cat_cols) == 0:

            self.add_section(
                "Categorical Feature Quality",
                "<p>No categorical features detected.</p>"
            )

            return

        html = ""

        for col in cat_cols:

            total = len(self.df_analysis[col])

            missing_count = self.df_analysis[col].isnull().sum()

            missing_pct = missing_count / total

            unique_count = self.df_analysis[col].nunique()

            html += f"<h3>{col}</h3>"

            html += (
                f"<p><b>Total rows:</b> {total} | "
                f"<b>Missing:</b> {missing_count} ({missing_pct*100:.2f}%) | "
                f"<b>Unique categories:</b> {unique_count}</p>"
            )

            warnings = []

            if missing_pct > high_missing_threshold:
                warnings.append(
                    f"⚠ High missing rate: {missing_pct*100:.2f}%"
                )

            if unique_count > high_cardinality_threshold:
                warnings.append(
                    f"⚠ High cardinality: {unique_count} unique values"
                )

            if warnings:

                html += (
                    "<p style='color:red;'>"
                    + " | ".join(warnings)
                    + "</p>"
                )

            value_counts = self.df_analysis[col].value_counts(
                dropna=False
            )

            top = value_counts.head(10).to_frame("count")

            top["percent"] = (
                top["count"] / total * 100
            ).round(2)

            html += "<h4>Top Categories</h4>"

            html += top.to_html()

        self.add_section("Categorical Feature Quality", html)

    # ---------------------------------------------------------
    # Run all checks
    # ---------------------------------------------------------

    def run_all(self):

        self.overview()
        self.missing_analysis()
        self.duplicate_analysis()
        self.numeric_distributions()
        self.outlier_analysis()
        self.cardinality()
        self.label_analysis()

    # ---------------------------------------------------------
    # Generate HTML report
    # ---------------------------------------------------------

    def generate_report(self):

        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        toc_html = "<div class='sidebar'><h2>Table of Contents</h2><ul>"

        for section in self.sections:

            toc_html += (
                f"<li><a href='#{section['id']}'>"
                f"{section['title']}</a></li>"
            )

        toc_html += "</ul></div>"

        sections_html = "<div class='main-content'>"

        sections_html += "<h1>Data Quality Report</h1>"

        sections_html += f"<p><b>Dataset:</b> {self.file_path}</p>"

        sections_html += (
            f"<p><b>Report Generated:</b> {timestamp}</p>"
        )

        for section in self.sections:

            sections_html += (
                f"<h2 id='{section['id']}' class='collapsible'>"
                f"{section['title']}</h2>"
            )

            sections_html += (
                f"<div class='content'>{section['content']}</div>"
            )

        sections_html += "</div>"

        html = f"""
        <html>
        <head>
        <title>Data Quality Report</title>

        <style>

        html {{
            scroll-behavior: smooth;
        }}

        body {{
            font-family: Arial;
            margin:0;
            display:flex;
        }}

        .sidebar {{
            position:fixed;
            width:250px;
            height:100%;
            overflow:auto;
            background:#f5f5f5;
            padding:20px;
            border-right:1px solid #ccc;
        }}

        .sidebar ul {{
            list-style:none;
            padding-left:0;
        }}

        .sidebar li {{
            margin-bottom:10px;
        }}

        .sidebar a {{
            text-decoration:none;
            color:#2c3e50;
        }}

        .sidebar a.active {{
            font-weight:bold;
            color:#e74c3c;
        }}

        .main-content {{
            margin-left:300px;
            padding:30px;
        }}

        h2 {{
            cursor:pointer;
            border-bottom:2px solid #ccc;
        }}

        .content {{
            margin-bottom:20px;
        }}

        table {{
            border-collapse:collapse;
            width:100%;
        }}

        table, th, td {{
            border:1px solid #ccc;
        }}

        th, td {{
            padding:8px;
        }}

        th {{
            background:#f5f5f5;
        }}

        </style>

        </head>

        <body>

        {toc_html}

        {sections_html}

        <script>

        const sections = document.querySelectorAll('.main-content h2');
        const tocLinks = document.querySelectorAll('.sidebar a');

        window.addEventListener('scroll', () => {{

            let scrollPos = window.scrollY + 10;

            sections.forEach((section, index) => {{

                if(scrollPos >= section.offsetTop) {{

                    tocLinks.forEach(link =>
                        link.classList.remove('active'));

                    tocLinks[index].classList.add('active');

                }}

            }});

        }});

        const collapsibles =
            document.querySelectorAll('h2.collapsible');

        collapsibles.forEach(h => {{

            h.addEventListener('click', () => {{

                const content = h.nextElementSibling;

                if(content.style.display === "none") {{
                    content.style.display = "block";
                }}
                else {{
                    content.style.display = "none";
                }}

            }});

        }});

        </script>

        </body>
        </html>
        """

        report_path = os.path.join(self.output_dir, "index.html")

        with open(report_path, "w", encoding="utf-8") as f:
            f.write(html)

        #print("Report generated:", report_path)