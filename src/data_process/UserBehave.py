#用户行为分析，行为路径分析那里没有按照日期来滤算，v2加上
#需要将用户行为这一块查询好的语句以视图方式存入duckdb，以便dashboard步骤读取
import os
import sys
import duckdb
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

#先看数据概况,全月去重，涉及了多少独立用户，发生了多少段session
#一段session里可能有cart也有view，注意总数不一致
def summary():
    with dbc.rConnect() as con:
        return con.execute(f"""
                SELECT
                event_type,
                COUNT(*) AS event_count,
                COUNT(DISTINCT user_id) AS user_count,
                COUNT(DISTINCT user_session) AS session_count
            FROM {dataSource}
            WHERE event_type IN ('view', 'cart', 'purchase')
            GROUP BY event_type
            ORDER BY CASE event_type
                WHEN 'view' THEN 1
                WHEN 'cart' THEN 2
                WHEN 'purchase' THEN 3
            END
        """).df()
        
#日均统计量  
def daily():
    with dbc.rConnect() as con:
        return con.execute(f"""
        SELECT
            CAST("date" AS DATE) AS stat_date,
            -- 每日浏览总数
            COUNT(*) FILTER (
                        WHERE event_type = 'view'
                    ) AS daily_pv,

            COUNT(DISTINCT user_id) FILTER (
                        WHERE event_type = 'view'
                    ) AS daily_uv,
                    -- 当天有 view 行为的不同用户数。
                    -- 同一用户当天浏览多次也只算一个 UV

            ROUND(
                    1.0 * COUNT(*) FILTER (WHERE event_type = 'view')
                    / NULLIF(
                    COUNT(DISTINCT user_id)
                    FILTER (WHERE event_type = 'view'),
                    0),2
                    ) AS daily_averPV,
                    -- 平均每个浏览用户当天看了几次。
                    -- 乘以 1.0 是为了进行小数除法，避免整数除法
                    -- NULLIF(分母, 0) 会在 UV 为 0 时返回 NULL，避免除以 0
                    -- ROUND(..., 2) 将结果保留两位小数

            COUNT(*) FILTER (
                        WHERE event_type = 'cart'
                    ) AS cart_count,
                    -- 统计当天加入购物车事件的记录数

            COUNT(DISTINCT user_id) FILTER (
                        WHERE event_type = 'cart'
                    ) AS cart_users,
                    -- 统计加购物车行为的用户数

            COUNT(*) FILTER (
                        WHERE event_type = 'purchase'
                    ) AS purchase_count,
                    -- 统计当天购买事件的记录数

            COUNT(DISTINCT user_id) FILTER (
                        WHERE event_type = 'purchase'
                    ) AS purchase_users
                    -- 统计当天至少发生一次购买行为的不同用户数

        FROM {dataSource} -- 指定数据来源；这里的 data_source 应指向你的 Parquet 文件或 DuckDB 表           
        GROUP BY stat_date   -- 按日期分组，每个日期生成一行统计结果         
        ORDER BY stat_date  -- 按日期从早到晚排列结果
                    """).df()
        
#时段流量
def hour():
 with dbc.rConnect() as con:
        return con.execute(f"""
        SELECT
                "hour" AS stat_hour,
            COUNT(*) FILTER (
                        WHERE event_type = 'view'
                    ) AS hour_pv,
                    -- 只统计 event_type 为 view 的记录行数
                    -- 每条记录算一次商品浏览事件，作为当天的 PV

            COUNT(DISTINCT user_id) FILTER (
                        WHERE event_type = 'view'
                    ) AS 时段用户活跃量,
                    -- 只看 view 记录，并统计其中不同 user_id 的数量
                    -- 同一用户当天浏览多次也只算一个 UV

            ROUND(
                    1.0 * COUNT(*) FILTER (WHERE event_type = 'view')
                    / NULLIF(
                    COUNT(DISTINCT user_id)
                    FILTER (WHERE event_type = 'view'),
                    0),2
                    ) AS hour_pvUv,
                    -- 用当天的 PV 除以 UV，计算人均浏览次数
                    -- 乘以 1.0 是为了进行小数除法，避免整数除法
                    -- NULLIF(分母, 0) 会在 UV 为 0 时返回 NULL，避免除以 0
                    -- ROUND(..., 2) 将结果保留两位小数
                    -- 给结果列起名为 daily_pv_per_uv

            COUNT(*) FILTER (
                        WHERE event_type = 'cart'
                    ) AS cart_count,
                    -- 统计当天加入购物车事件的记录数

            COUNT(DISTINCT user_id) FILTER (
                        WHERE event_type = 'cart'
                    ) AS cart_users,
                    -- 统计当天至少发生一次加购行为的不同用户数

            COUNT(*) FILTER (
                        WHERE event_type = 'purchase'
                    ) AS purchase_count,
                    -- 统计当天购买事件的记录数

            COUNT(DISTINCT user_id) FILTER (
                        WHERE event_type = 'purchase'
                    ) AS purchase_users
                    -- 统计当天至少发生一次购买行为的不同用户数

        FROM {dataSource}
            -- 指定数据来源；这里的 data_source 应指向你的 Parquet 文件或 DuckDB 表

        GROUP BY stat_hour

        ORDER BY stat_hour
        """).df()


# def month():



#用户七日留存率
# 四周周间留存率
# 先给用户记录去重，每用户每周只保留一条。然后选择用户活跃的第一周
# 后再统计后一周，两周等用户返回没有。

def userSave():
    with dbc.rConnect() as con:
        return con.execute(f"""
            WITH weekly_active AS (
                -- 每个用户每周只保留一条活跃记录；用于最后算总的活跃周数，DuckDB 的 week 从周一开始
                SELECT DISTINCT
                    user_id,
                    CAST(date_trunc('week', CAST("date" AS DATE)) AS DATE) AS active_week
                FROM {dataSource}
                WHERE user_id IS NOT NULL 
            ),
            --统计出来是用户id和活跃过的周两列对照
            
            first_active AS (
                -- 用户挑出生周
                SELECT
                    user_id,
                    MIN(active_week) AS cohort_week
                FROM weekly_active
                GROUP BY user_id
            ),
            
            cohort_size AS (
                -- 每个出生周的总用户数
                SELECT
                    cohort_week,
                    COUNT(*) AS cohort_users
                FROM first_active
                GROUP BY cohort_week
            ),
            cohort_returns AS (
                -- 统计每个 cohort 在后续第 1、2、3、4 周活跃的用户数
                SELECT
                    f.cohort_week,
                    COUNT(DISTINCT f.user_id) FILTER (
                        WHERE w.active_week = CAST(f.cohort_week + INTERVAL 1 WEEK AS DATE)
                    ) AS w1_return_users,
                    COUNT(DISTINCT f.user_id) FILTER (
                        WHERE w.active_week = CAST(f.cohort_week + INTERVAL 2 WEEK AS DATE)
                    ) AS w2_return_users,
                    COUNT(DISTINCT f.user_id) FILTER (
                        WHERE w.active_week = CAST(f.cohort_week + INTERVAL 3 WEEK AS DATE)
                    ) AS w3_return_users,
                    COUNT(DISTINCT f.user_id) FILTER (
                        WHERE w.active_week = CAST(f.cohort_week + INTERVAL 4 WEEK AS DATE)
                    ) AS w4_return_users
                FROM first_active f
                LEFT JOIN weekly_active w
                    ON f.user_id = w.user_id
                GROUP BY f.cohort_week
            ),
            date_range AS (
                -- 数据中最后一天，用来判断某个留存周是否已经完整经过
                SELECT MAX(CAST("date" AS DATE)) AS last_active_date
                FROM {dataSource}
            )
            SELECT
                s.cohort_week,
                s.cohort_users,

                r.w1_return_users,
                CASE
                    -- 第 1 周结束日是 cohort 周之后第二周的周日
                    WHEN m.last_active_date >= CAST(
                        s.cohort_week + INTERVAL 2 WEEK - INTERVAL 1 DAY AS DATE
                    )
                    THEN ROUND(100.0 * r.w1_return_users / NULLIF(s.cohort_users, 0), 2)
                    ELSE NULL
                END AS w1_retention_pct,

                r.w2_return_users,
                CASE
                    WHEN m.last_active_date >= CAST(
                        s.cohort_week + INTERVAL 3 WEEK - INTERVAL 1 DAY AS DATE
                    )
                    THEN ROUND(100.0 * r.w2_return_users / NULLIF(s.cohort_users, 0), 2)
                    ELSE NULL
                END AS w2_retention_pct,

                r.w3_return_users,
                CASE
                    WHEN m.last_active_date >= CAST(
                        s.cohort_week + INTERVAL 4 WEEK - INTERVAL 1 DAY AS DATE
                    )
                    THEN ROUND(100.0 * r.w3_return_users / NULLIF(s.cohort_users, 0), 2)
                    ELSE NULL
                END AS w3_retention_pct,

                r.w4_return_users,
                CASE
                    WHEN m.last_active_date >= CAST(
                        s.cohort_week + INTERVAL 5 WEEK - INTERVAL 1 DAY AS DATE
                    )
                    THEN ROUND(100.0 * r.w4_return_users / NULLIF(s.cohort_users, 0), 2)
                    ELSE NULL
                END AS w4_retention_pct

            FROM cohort_size s
            JOIN cohort_returns r USING (cohort_week)
            CROSS JOIN date_range m
            ORDER BY s.cohort_week
        """).df()


# 每日跳失率（按会话开始日期归属），看每天有多少人“只瞄了一眼就走”。
def userLose():
    with dbc.rConnect() as con:
        return con.execute(f"""
            WITH session_stats AS (
                -- 每个会话统计事件数、view 数，以及会话首次出现日期
                SELECT
                    user_id,
                    user_session,
                    MIN(CAST("date" AS DATE)) AS session_start_date,
                    COUNT(*) AS event_count,
                    COUNT(*) FILTER (WHERE event_type = 'view') AS view_count
                FROM {dataSource}
                WHERE user_session IS NOT NULL
                GROUP BY user_id, user_session
            )
            SELECT
                session_start_date AS stat_date,
                COUNT(*) AS total_sessions,

                -- 这里将“只有一个事件且该事件是 view”的会话作为跳失会话
                COUNT(*) FILTER (
                    WHERE event_count = 1 AND view_count = 1
                ) AS bounced_sessions,

                ROUND(
                    100.0 * COUNT(*) FILTER (
                        WHERE event_count = 1 AND view_count = 1
                    ) / NULLIF(COUNT(*), 0),
                    2
                ) AS bounce_rate_pct

            FROM session_stats
            GROUP BY session_start_date
            ORDER BY stat_date
        """).df()
        
#转化漏斗
def CF():
    # 转化漏斗：浏览 → 加购 → 购买
    #购物车能很大程度反馈或促进用户的购物心理，所以单独做一个关于购物车的数据分析
    #推理用户浏览之后，是直接溜了，还是加入购物车然后购买，还是直接购买
    with dbc.rConnect() as con:
        return con.execute(f"""
            WITH user_metrics AS (
                -- 按用户汇总事件次数，并记录用户是否发生过各类行为
                SELECT
                    user_id,

                    -- 统计这个用户的 view 事件次数
                    COUNT(*) FILTER (
                        WHERE event_type = 'view'
                    ) AS view_events,

                    -- 统计这个用户的 cart 事件次数
                    COUNT(*) FILTER (
                        WHERE event_type = 'cart'
                    ) AS cart_events,

                    -- 统计这个用户的 purchase 事件次数
                    COUNT(*) FILTER (
                        WHERE event_type = 'purchase'
                    ) AS purchase_events,

                    -- 标记用户是否至少发生过一次 view
                    MAX(CASE WHEN event_type = 'view' THEN 1 ELSE 0 END) AS has_view,

                    -- 标记用户是否至少发生过一次 cart
                    MAX(CASE WHEN event_type = 'cart' THEN 1 ELSE 0 END) AS has_cart,

                    -- 标记用户是否至少发生过一次 purchase
                    MAX(CASE WHEN event_type = 'purchase' THEN 1 ELSE 0 END) AS has_purchase

                -- 从清洗后的 Parquet 数据读取行为记录
                FROM {dataSource}

                -- 每个用户生成一行汇总；user_id 为空的记录也会参与事件次数统计
                GROUP BY user_id
            ),
            --上面是从用户角度进行分析，更多时候是从行为的角度进行统计
            
            funnel_metrics AS (
                -- 总的事件次数和总人数，下面会按照三种路径分别统计，这是很重要的一步
                --由于在上一步做了浏览，加购和购物三种行为的标识，这里直接统计标识就行了
                SELECT
                    SUM(view_events) AS view_event_count,
                    SUM(cart_events) AS cart_event_count,
                    SUM(purchase_events) AS purchase_event_count,

                    -- 至少浏览过一次的用户数
                    COUNT(DISTINCT user_id) FILTER (
                        WHERE has_view = 1
                    ) AS view_users,

                    -- 同时有浏览和加购行为的用户数
                    COUNT(DISTINCT user_id) FILTER (
                        WHERE has_view = 1 AND has_cart = 1
                    ) AS view_cart_users,

                    -- 浏览、加购、购买三种行为都发生过的用户数
                    COUNT(DISTINCT user_id) FILTER (
                        WHERE has_view = 1
                          AND has_cart = 1
                          AND has_purchase = 1
                    ) AS view_cart_purchase_users

                -- 对上一步生成的每用户汇总结果做全月汇总
                FROM user_metrics
            )
            --但是上述代码相对粗糙关键理解：这是“交集”，不是“路径”。
            --view_cart_users 只要求“这个用户全月既浏览过、又加购过”，不要求加购发生在浏览之后。
            --view_cart_purchase_users 只要求“三种都发生过”，不要求先看再加购再买。
            --也没有时间窗口限制：10月1日买、10月30日看，也算“三种都发生过”。
            
            
            -- 输出漏斗各阶段的事件数、用户数和转化率
            SELECT
                view_event_count,
                cart_event_count,
                purchase_event_count,

                -- 事件次数口径：加购事件数 ÷ 浏览事件数
                ROUND(
                    100.0 * cart_event_count / NULLIF(view_event_count, 0),
                    2
                ) AS event_view_to_cart_pct,

                -- 事件次数口径：购买事件数 ÷ 加购事件数
                ROUND(
                    100.0 * purchase_event_count / NULLIF(cart_event_count, 0),
                    2
                ) AS event_cart_to_purchase_pct,

                -- 事件次数口径：购买事件数 ÷ 浏览事件数
                ROUND(
                    100.0 * purchase_event_count / NULLIF(view_event_count, 0),
                    2
                ) AS event_view_to_purchase_pct,

                view_users,
                view_cart_users,
                view_cart_purchase_users,

                -- 用户口径：有浏览和加购行为的用户 ÷ 浏览用户
                ROUND(
                    100.0 * view_cart_users / NULLIF(view_users, 0),
                    2
                ) AS user_view_to_cart_pct,

                -- 用户口径：三种行为都发生过的用户 ÷ 有浏览和加购行为的用户
                ROUND(
                    100.0 * view_cart_purchase_users / NULLIF(view_cart_users, 0),
                    2
                ) AS user_cart_to_purchase_pct,

                -- 用户口径：三种行为都发生过的用户 ÷ 浏览用户
                ROUND(
                    100.0 * view_cart_purchase_users / NULLIF(view_users, 0),
                    2
                ) AS user_view_to_purchase_pct

            -- 从全月汇总结果读取指标
            FROM funnel_metrics
        """).df()       
        
#用于评估用户价值，隶属于一个什么CRM，听起来应该是策略思想
#R：最近一次消费时间，总消费频率，总消费金额。按单个用户来统计
def RFM():
    with dbc.rConnect() as con:
        return con.execute(f"""
            WITH analysis_date AS (
                -- 以数据最后一天的次日作为计算 R 的统一基准日
                SELECT CAST(
                    MAX(CAST("date" AS DATE)) + INTERVAL 1 DAY
                    AS DATE
                ) AS analysis_date
                FROM {dataSource}
            ),
            purchase_metrics AS (
                -- 每个用户汇总：最近购买日、购买事件数、购买会话数、消费金额
                SELECT
                    user_id,
                    MAX(CAST("date" AS DATE)) AS last_purchase_date,
                    COUNT(*) AS purchase_event_count,
                    COUNT(DISTINCT user_session) AS purchase_session_count,
                    -- 没有 quantity，按每次购买 1 件近似，M = SUM(price)
                    SUM(price) AS M_total_price
                FROM {dataSource}
                WHERE event_type = 'purchase'
                  AND user_id IS NOT NULL
                GROUP BY user_id
            ),
            rawRFM AS (
                SELECT
                    p.user_id,
                    p.last_purchase_date,
                    a.analysis_date,

                    -- R：距最近一次购买多少天，越小越近
                    date_diff('day', p.last_purchase_date, a.analysis_date) AS R_days,

                    -- F：购买会话数
                    p.purchase_session_count AS F_sessions,

                    -- 辅助列：购买事件数
                    p.purchase_event_count,

                    -- M 放最后：消费金额
                    p.M_total_price AS M_total_price

                FROM purchase_metrics p
                CROSS JOIN analysis_date a
            ),
            rfm_scored AS (
                SELECT
                    *,
                    -- R 分：距今天数越小越好
                    CASE
                        WHEN R_days <= 3  THEN 5
                        WHEN R_days <= 7  THEN 4
                        WHEN R_days <= 14 THEN 3
                        WHEN R_days <= 21 THEN 2
                        ELSE 1
                    END AS R_score,
                    -- F 分：购买会话数越多越好
                    CASE
                        WHEN F_sessions >= 10 THEN 5
                        WHEN F_sessions >= 5  THEN 4
                        WHEN F_sessions >= 3  THEN 3
                        WHEN F_sessions >= 2  THEN 2
                        ELSE 1
                    END AS F_score,
                    -- M 分：金额越高越好
                    CASE
                        WHEN M_total_price >= 1000 THEN 5
                        WHEN M_total_price >= 500  THEN 4
                        WHEN M_total_price >= 200  THEN 3
                        WHEN M_total_price >= 100  THEN 2
                        ELSE 1
                    END AS M_score
                FROM rawRFM
            ),
            rfm_classified AS (
                SELECT
                    *,
                    -- 以 3 分为界切高/低
                    CASE WHEN R_score >= 3 THEN '高' ELSE '低' END AS R_level,
                    CASE WHEN F_score >= 3 THEN '高' ELSE '低' END AS F_level,
                    CASE WHEN M_score >= 3 THEN '高' ELSE '低' END AS M_level,
                    -- 经典八类
                    CASE
                        WHEN R_score >= 3 AND F_score >= 3 AND M_score >= 3 THEN '重要价值客户'
                        WHEN R_score <  3 AND F_score >= 3 AND M_score >= 3 THEN '重要保持客户'
                        WHEN R_score >= 3 AND F_score <  3 AND M_score >= 3 THEN '重要发展客户'
                        WHEN R_score <  3 AND F_score <  3 AND M_score >= 3 THEN '重要挽留客户'
                        WHEN R_score >= 3 AND F_score >= 3 AND M_score <  3 THEN '一般价值客户'
                        WHEN R_score <  3 AND F_score >= 3 AND M_score <  3 THEN '一般保持客户'
                        WHEN R_score >= 3 AND F_score <  3 AND M_score <  3 THEN '一般发展客户'
                        ELSE '一般挽留客户'
                    END AS class
                FROM rfm_scored
            )
            SELECT
                class                                          AS 客户分类,
                COUNT(*)                                       AS 用户数,
                ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS 占比_pct,
                ROUND(AVG(R_days), 1)                          AS 平均R_天数,
                ROUND(AVG(F_sessions), 2)                      AS 平均F_会话数,
                ROUND(AVG(M_total_price), 2)                   AS 平均M_金额,
                ROUND(SUM(M_total_price), 2)                   AS 总M_金额,
                ROUND(AVG(R_score), 2)                         AS 平均R分,
                ROUND(AVG(F_score), 2)                         AS 平均F分,
                ROUND(AVG(M_score), 2)                         AS 平均M分
            FROM rfm_classified
            GROUP BY class
            ORDER BY 用户数 DESC
        """).df()
        

        
        
        
if __name__ == "__main__":
    dbc.tableSave({
        "DB_summary":   summary(),
        "DB_daily":     daily(),
        "DB_hour":      hour(),
        "DB_retention": userSave(),
        "DB_bounce":    userLose(),
        "DB_funnel":    CF(),
        "DB_rfm":       RFM(),
    })
    print(dbc.tableList().to_string(index=False))