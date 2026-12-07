import duckdb
import os
import pandas as pd
from dotenv import load_dotenv
from contextlib import contextmanager

#采用.env文件处理
load_dotenv()
DBPath=os.getenv("DuckDB_path")
DBVersion=os.getenv("DBversion","v1.5.6")

def ensureDatabase():
    """
    检测数据库是否存在，不存在则自动创建目录和库文件
    """
    if not DBPath:
        raise ValueError("请在 .env 文件中配置 DuckDB_path")

    # 1. 获取数据库所在文件夹路径
    db_dir = os.path.dirname(DBPath)
    
    # 2. 如果文件夹不存在，先创建文件夹
    if db_dir and not os.path.exists(db_dir):
        os.makedirs(db_dir, exist_ok=True)
        print(f"[INFO] 已自动创建目录: {db_dir}")

    # 3. 如果数据库文件不存在，则创建它
    if not os.path.exists(DBPath):
        print(f"[INFO] 数据库文件不存在，正在初始化: {DBPath}")
        # 连接一下会自动创建文件，指定兼容版本避免 VS Code 插件读不了
        con = duckdb.connect(DBPath, config={'storage_compatibility_version': DBVersion})
        con.close()
        print(f"[OK] 数据库初始化成功！(兼容版本: {DBVersion})")



@contextmanager
def rwConnect():
    #读写连接
    ensureDatabase()
    con=None
    try:
        con=duckdb.connect(DBPath,read_only=False,config={'storage_compatibility_version': DBVersion})
        yield con
    except duckdb.IOException as e:
        print(f"写锁占用中，错误：{e}")
        raise
    finally:
        if con:
            con.close()
    

@contextmanager
def rConnect():
    #只读连接
    ensureDatabase()
    con=None
    try:
        con=duckdb.connect(DBPath,read_only=True)
        yield con
    finally:
        if con:
            con.close()

#存表到数据库里,通过先注册视图再复写成表的方式
def tableSave(tables: dict[str,pd.DataFrame]) -> None:
    with rwConnect() as con:
        con.sql("SELECT current_database()").show()
        print(con.sql("PRAGMA database_list").df())
        for name,df in tables.items():
            con.register("_tmp_df",df)
            con.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM _tmp_df")
            con.unregister("_tmp_df")
            print(f"[OK] {name}: {len(df)} 行, {len(df.columns)} 列")
    
    
def tableList():
    with rConnect() as con:
        return con.sql("SHOW TABLES").df()
    

