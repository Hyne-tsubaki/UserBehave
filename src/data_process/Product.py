import duckdb
import os
import sys
from dotenv import load_dotenv


#读文件,转读入的sql语句
load_dotenv()
parquetPath=os.getenv("PARQUET_PATH")
if not parquetPath:
    raise ValueError(".env未配置parquet文件路径")
sqlPPath=("'" + parquetPath.replace("\\", "/").replace("'", "''") + "'")
dataSource=f"read_parquet({sqlPPath})"

currentDIR=os.path.dirname(os.path.abspath(__file__))
rootDIR=os.path.abspath(os.path.join(currentDIR,"..",".."))
sys.path.append(rootDIR)
from src.utils import dbConnect as dbc

#先做价格分布分析，品类
#不同品类的价格分布
def differCataPrice():
    #先统计所有品类最高价格、最低价格，中位数，平均数，商品总量
    #for top品类榜单，散点气泡图
    with dbc.rConnect() as con:
        con.sql("SELECT current_database()").show()
        return con.execute(f"""
            SELECT
                category_code,
                SPLIT_PART(category_code,'.',1)AS main_catagory, --切大类
                COUNT(DISTINCT product_id) AS product_count,
                
                ROUND(AVG(price),2) as aver_price,
                ROUND(MEDIAN(price),2)as mid_price,
                MAX(price)as max_price,
                MIN(price)as min_price,
            
            FROM {dataSource}
            WHERE  category_code IS NOT NULL
            GROUP BY category_code
            ORDER BY product_count DESC
                           """).df()
        
#销量前20的品类价格箱线图
def fourCataData():
    with dbc.rConnect() as con:
        return con.execute(f"""
            WITH top20 AS (
                -- 按购买事件数选销量 top20 品类
                SELECT
                    category_code,
                    COUNT(*) AS sales_cnt
                FROM {dataSource}
                WHERE event_type = 'purchase'
                  AND category_code IS NOT NULL
                GROUP BY category_code
                ORDER BY sales_cnt DESC
                LIMIT 20
            )
            SELECT
                d.category_code,
                t.sales_cnt,
                d.price
            FROM {dataSource} d
            JOIN top20 t
              ON d.category_code = t.category_code
            WHERE d.event_type = 'purchase'
              AND d.price > 0
            ORDER BY t.sales_cnt DESC, d.price
        """).df()
#动态查询表v2再去实现了

#品牌表现,但要注意，brand下商品数多的品牌极有可能产生天然的数据溢出，
# 也许需要设计一个比值来处理这个问题

def brandBasic():
    with dbc.rConnect()as con:
        return con.execute(f"""
               SELECT
               brand,
               COUNT(DISTINCT product_id) AS product_count,
               COUNT(*) FILTER (WHERE event_type = 'view')     AS brand_view,
                COUNT(*) FILTER (WHERE event_type = 'cart')     AS brand_cart,
                COUNT(*) FILTER (WHERE event_type = 'purchase') AS brand_pur,
                
                ROUND(SUM(price) FILTER (WHERE event_type=='purchase'),2) as brandPrice,
                ROUND(MEDIAN(price) FILTER (WHERE event_type=='purchase'),2) as midPrice,
                ROUND(AVG(price) FILTER (WHERE event_type=='purchase'),2) as averPrice
                                
                FROM {dataSource}                            
                WHERE  brand IS NOT NULL
                GROUP BY brand  
                ORDER BY brand_pur DESC""").df()
        

#品牌转化率,按照人头来算，浏览商品并加购的人需要是同一个人才行
def brandRate():
    with dbc.rConnect() as con:
        return con.execute(f"""
            WITH user_brand as(
                SELECT
                    user_id,
                    brand,
                    MAX(CASE WHEN event_type = 'view'     THEN 1 ELSE 0 END) AS has_view,
                    MAX(CASE WHEN event_type = 'cart'     THEN 1 ELSE 0 END) AS has_cart,
                    MAX(CASE WHEN event_type = 'purchase'     THEN 1 ELSE 0 END) AS has_pur,
                    SUM(price) FILTER (WHERE event_type='purchase') AS user_toal_pur
                    
                    FROM {dataSource}
                    GROUP BY brand,user_id     
                    )
                SELECT
                    brand,
                    --用人数来做浏览量的转化部分
                    COUNT(*) FILTER (WHERE has_view = 1) AS rate_view,
                    COUNT(*) FILTER (WHERE has_cart = 1) AS rate_cart,
                    COUNT(*) FILTER (WHERE has_pur = 1) AS  rate_pur,
                    
                    ROUND(100.0* COUNT(*) FILTER (WHERE has_view=1 AND has_cart=1)/
                    NULLIF(COUNT(*) FILTER (WHERE has_view=1),0)
                    ,2) AS user_viewCart_rate,
                    
                    ROUND(100.0* COUNT(*) FILTER (WHERE has_view=1 AND has_pur=1)/
                    NULLIF(COUNT(*) FILTER (WHERE has_view=1),0)
                    ,2) AS user_viewPur_rate,
                    
                    ROUND(100.0* COUNT(*) FILTER (WHERE has_cart=1 AND has_pur=1)/
                    NULLIF(COUNT(*) FILTER (WHERE has_cart=1),0)
                    ,2) AS user_cartPur_rate,
                    
                    FROM user_brand
                    GROUP BY brand
                    ORDER BY rate_view DESC
                                """).df()


if __name__ == "__main__":
    dbc.tableSave({
            "DB_differcataPrice":   differCataPrice(),
            "DB_fourCataData":   fourCataData(),
            "DB_brandBasic":   brandBasic(),
            "DB_brandRate":   brandRate(),
        })
    print(dbc.tableList().to_string(index=False))