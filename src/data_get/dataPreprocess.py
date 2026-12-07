import pandas as pd
import numpy as np
import os
import sys
from datetime import datetime

currentDIR=os.path.dirname(os.path.abspath(__file__))
rootDIR=os.path.abspath(os.path.join(currentDIR,"..",".."))
sys.path.append(rootDIR)
from src.utils.reportWriter import log

filePath=r"D:\code\UserBehave\data\raw\data_set\2019-Oct.csv"
outPath=r"D:\code\UserBehave\data\processed\2019-Oct-clean.parquet"

#basic info
def basic(df,name):
    print (df.info())
    msgBasic=(f"------{name}数据浏览------\n"
              f"time:{datetime.now().strftime('[%Y-%m-%d %H:%M:%S]')}\n"
              f"字段名称：{df.columns.tolist()}\n"
              f"数据类型：{df.dtypes.to_string()}\n"
              f"行，列数：{df.shape}\n"
              f"前五行：{df.head().to_string()}\n"
              f"\n============================\n")
    return msgBasic


#missingData
def checkMissdata(df):
    #先将整表判空，再按列统计空值，注意是按列，最终将每列有多少空值，列字段名输出。
    missing=df.isnull().sum().to_frame("missing_data_column")
        #新增一列算空值率，就是哪一列的空值含量最高，然后按空值最多的顺序往下排
        #理论上来说还可以增加去换行符制表符一类的工序，包括把null转为字符串后再洗，介于这个数据集比较干净我就懒得搞了
    missing["missRate"]=missing["missing_data_column"]/len(df)
    missing["missRate"] = (missing["missRate"] * 100).round(2).astype(str) + "%"
    msgMiss=(f"缺值率排序：{missing.sort_values("missing_data_column",ascending=False)}\n"
             f"\n================================================================\n")
    return msgMiss

#duplicateData
def checkDuplicate(df):
    FULLdup=df.duplicated()
    #对于通用，多张数据表，我们可以采用候选池做法，不过这里已经看过了就单独定制一下吧
    #  candidate_keys = ["visitorid", "user_id", "itemid", "product_id",
    #                       "event", "event_type", "property", "timestamp",
    #                       "parentid", "categoryid"]
    #     key_cols = [c for c in candidate_keys if c in df.columns]
    
    business_keys = ['user_id', 'product_id', 'event_type', 'event_time','user_session']
    
    # 【核心修正】先在外部把业务键重复的文本算好
    if all(col in df.columns for col in business_keys):
        KEYdup = df.duplicated(subset=business_keys).sum()
        # 这里算好占比的字符串
        key_msg = f"业务键重复行 {KEYdup}，占比 {KEYdup/len(df):.4%}"
    else:
        key_msg = "无业务键重复"
        
    # 拿到前几行样例
    dup_sample = df[df.duplicated(keep=False)].head().to_string() if FULLdup.sum() > 0 else '无完全重复行'

    # 现在组装字符串就极其干净了，没有任何复杂的逻辑
    msgDupli = (f"完全重复行数：{FULLdup.sum()}，占比 {FULLdup.mean():.4%}\n"
                f"重复样例：\n{dup_sample}\n"
                f"业务键 {business_keys} {key_msg}\n"
                f"\n===========================================================\n")
    return msgDupli

#outlierData,检查最小时间与最大时间是否有超出范围的值
# 如果有就直接删除，在这个查看函数里直接操作,这个数据集没有所以我懒得写
def Outlier(df):
    minT=df['event_time'].min()
    maxT=df['event_time'].max()
    msgOut=(f"最大时间{maxT},最小时间{minT}")
    return msgOut



#总报告文件
def dataread(filepath,df):
    try:
        
        LOGmsg="".join([
        basic(df,os.path.basename(filepath)),
        checkMissdata(df),
        checkDuplicate(df),
        Outlier(df)        
        ])
        log(LOGmsg)
    except FileNotFoundError:
        print("文件不存在，请重新查找！")
        return 0

#数据预处理
#datetime就不转编码映射了，数据量太大
def transTime(df):
    df['event_time']=df['event_time'].str.replace(' UTC','',regex=False)
    df['event_time']=pd.to_datetime(df['event_time'],format='%Y-%m-%d %H:%M:%S')
    
    df['date']=df['event_time'].dt.date
    df['hour'] = df['event_time'].dt.strftime('%H')
    df['month']=df['event_time'].dt.month
    
    transTmsg=(f"已完成时间序列处理，预览如下：\n"
               f"{df[['event_time', 'date', 'hour','month']].head()}\n"
                )
    return transTmsg


def mvNAN(df):
    #去空
    df=df.dropna(subset=["user_session"]).copy()
    #补空,做基于用户时间上下文来进行的商品推断，细的回头再说
    #先按用户与时间聚合的排序，再按用户和品类分组，然后在分好的组里向前填向后填
   # 临时行号，用于保留原索引并打印前后样例
    row_id_col = "__fill_row_id"
    while row_id_col in df.columns:
        row_id_col += "_"
    df[row_id_col] = range(len(df))

    # 清理品牌和品类文本  文本标准化，转为str类型，去掉前后隐藏的空格，将原为空格的行转为NA空值
    #以及转化brand为小写
    for col in ["brand", "category_code"]:
        df[col] = (
            df[col]
            .astype("string")
            .str.strip()
            .replace("", pd.NA)
        )
    df["brand"] = df["brand"].str.lower()

    

    # 保存所有原始缺失品牌的行号
    original_brand_missing_ids = set(
        df.loc[df["brand"].isna(), row_id_col]
    )

    # 按 product_id 统计已知品牌，一个筛选的案例，可以参照这个去写
    # 只有该商品的已知品牌完全一致时，才用它填充
    known_brand = df.dropna(
        subset=["product_id", "brand"]
    )[["product_id", "brand"]]

    brand_counts = (
        known_brand.groupby(["product_id", "brand"])
        .size()
        .reset_index(name="count")
    )
    brand_counts["brand_nunique"] = (
        brand_counts.groupby("product_id")["brand"]
        .transform("nunique")
    )
    #生成一个series字典，通过map函数来对照填充这张表
    brand_mapping = (
        brand_counts[brand_counts["brand_nunique"] == 1]
        .drop_duplicates("product_id")
        .set_index("product_id")["brand"]
    )
    missing_brand = df["brand"].isna()
    df.loc[missing_brand, "brand"] = (
        df.loc[missing_brand, "product_id"].map(brand_mapping)
    )


    # 标记品牌来源：原始值、商品 ID 推断值、未知
    df["brand_fill_source"] = "observed"

    inferred_mask = (
        df[row_id_col].isin(original_brand_missing_ids)
        & df["brand"].notna()
    )
    df.loc[inferred_mask, "brand_fill_source"] = "product_id_inferred"
    df.loc[df["brand"].isna(), "brand_fill_source"] = "unknown_brand"

    # category_code 没有可匹配的已知值，不做上下文猜测
    category_unknown = int(df["category_code"].isna().sum())
    brand_unknown = int(df["brand"].isna().sum())

    #处理未知值，上面都看不懂喵我的脑子爆炸了喵
    df["brand"] = df["brand"].fillna("unknown_brand")
    df["category_code"] = df["category_code"].fillna("unknown_category")

    # 删除临时行号并返回 DataFrame
    df = df.drop(columns=[row_id_col])
    return df



def mvDup(df):
    rows_before = len(df)

    # 统计并删除完全重复的行，保留每组第一条
    exact_duplicate_count = int(
        df.duplicated(keep="first").sum()
    )
    df = df.drop_duplicates(keep="first").copy()

    rows_after = len(df)

    print("========== 完全重复行去重 ==========")
    print(f"去重前行数：{rows_before:,}")
    print(f"删除的完全重复多余行数：{exact_duplicate_count:,}")
    print(f"去重后行数：{rows_after:,}")

    # 检查业务键重复，但不删除
    business_keys = [
        "user_id",
        "product_id",
        "event_type",
        "event_time",
        "user_session",
    ]

    if all(col in df.columns for col in business_keys):
        business_duplicate_count = int(
            df.duplicated(
                subset=business_keys,
                keep="first"
            ).sum()
        )
        print(
            "去重后业务键重复多余行数"
            f"（仅检查，未删除）：{business_duplicate_count:,}"
        )

    return df



def dataHandle(filepath,df):
    transTime(df)
    df=mvDup(df)
    df=mvNAN(df)
    log("已完成数据时间转换去重去空，操作后数据状况如下")
    dataread(filepath,df)
    return df

if __name__=="__main__":
    
    print("路径文件是否存在：",os.path.exists(filePath),f"\n正在读取：{filePath}")
    df=pd.read_csv(filePath)
    dataread(filePath,df)
    df=dataHandle(filePath,df)
    print("已将数据以parquet形式导出")
    df.to_parquet(
    outPath,
    engine="pyarrow",
    compression="zstd",
    index=False
            )  
        