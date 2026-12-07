#微软软件太他妈垃圾了我要手打
import duckdb
import os
from dotenv import load_dotenv
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import dbConnect as dbc

load_dotenv()
OUT_DIR=os.getenv("picOUTDIR")


# 处理中文字体
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei"]
plt.rcParams["axes.unicode_minus"] = False

def heatmap():
    with dbc.rConnect() as con:
     #先将表置为df
        df=con.sql("SELECT * FROM DB_retention").df()   
     
        week_cols = ["w1_retention_pct", "w2_retention_pct", "w3_retention_pct", "w4_retention_pct"]
        week_labels = ["第1周", "第2周", "第3周", "第4周"]

        df["cohort_label"] = pd.to_datetime(df["cohort_week"]).dt.strftime("%Y-%m-%d")

        matrix = df.set_index("cohort_label")[week_cols]
        matrix.columns = week_labels

        # 画热力图
        fig, ax = plt.subplots(figsize=(8, max(3, len(matrix)*0.7)))
        sns.heatmap(
            matrix,
            annot=True,
            fmt=".1f",
            cmap="YlGnBu",
            cbar_kws={"label": "留存率 (%)"},
            linewidths=0.5,
            linecolor="white",
            mask=matrix.isna(),  # NULL 显示空白
            ax=ax,
        )

        ax.set_title("用户四周周间留存率热力图", fontsize=14)
        ax.set_xlabel("留存周次", fontsize=11)
        ax.set_ylabel("出生周", fontsize=11)

        plt.tight_layout()
        plt.savefig(os.path.join(OUT_DIR, "retention_heatmap.png"), dpi=200, bbox_inches="tight")
        plt.show()
    
if __name__ == "__main__":
    heatmap()
