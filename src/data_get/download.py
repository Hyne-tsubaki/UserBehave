import os
import kagglehub

if __name__=="__main__":
    output_dir = r"D:\code\UserBehave\data\raw\data_set"
    os.makedirs(output_dir, exist_ok=True)

    file_path = kagglehub.dataset_download(
        "mkechinov/ecommerce-behavior-data-from-multi-category-store",
        path="2019-Oct.csv",
        output_dir=output_dir
    )

    print("数据文件已保存到：", file_path)
    