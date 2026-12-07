import sys
import os
def log(msg,filepath=r"D:\code\UserBehave\logs\cleaning_report.txt"):
    print(msg)
    try:
        # 确保文件所在的目录存在，如果不存在则自动创建
        # os.path.abspath 确保跨平台路径正确
        dir_name = os.path.dirname(os.path.abspath(filepath))
        if not os.path.exists(dir_name):
            os.makedirs(dir_name, exist_ok=True)
        with open(filepath,mode='a',encoding='utf-8')as f:
            f.write(msg+"\n")
            print(f"已写入✅ 真实报告路径是：{os.path.abspath(filepath)}")
    except Exception as e:
        print(f"****************\n\n报告写入失败:{e}\n\n**********************")
    

