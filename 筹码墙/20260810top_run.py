#cdp_poc_total_ATR_top_runner.py

import os
import sys
import json
import datetime
#import requests
import numpy as np
import pandas as pd
import yfinance as yf
from tabulate import tabulate

from curl_cffi import requests


# 1. 获取当前目录和父目录的绝对路径
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)

# 2. 先插入父目录（此时父目录最优先）
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

# 3. 再插入当前目录（当前目录会把父目录挤到后面，从而变成“最优先”）
if current_dir not in sys.path:
    sys.path.insert(0, current_dir)

# 4. 此时可以直接导入，无需加任何点（.）或反斜杠（\）
from CDP_poc_config import stock_dict, OUTPUT_END_DATE, CURRENT_ATR_5
from common_stock_dict import stocks_dict
from common_stock import detect_stock_board_and_suffix


from export_cdp_to_excel import export_cdp_to_excel
from export_profit_margin_excel import export_profit_pool_to_excel

# 导入上面写好的核心逻辑组件
from cdp_poc_total_ATR_top import execute_all_period_pipeline

from common_atr import fetch_dynamic_atr
from common_Actual_Date_info import get_stock_metrics_by_calendar
from common_number import RoundingStyle
from common_yfinance import clean_and_standardize_sh_sz_data
    

  
if __name__ == "__main__":

    # 使用 curl_cffi 强行伪装成真实的真实 Chrome 浏览器
    session = requests.Session(impersonate="chrome")

    # =========================================================================
    # 🚨 【测试控制台核心变量配置区】
    # =========================================================================
    #target_stock = "688037.SS"  # 监控标的：芯源微
    
    # 打印最终结果1. 初始化一个空的总列表（放在循环外面）
    stocks_list = []
    profit_margin_pool = [] #利润率
    
    # 1. 设定你想作为第一个开始的股票代码 ###############
    #start_stock = "688085"
    start_stock = ""
    # 2. 将字典所有的 key 转换成纯列表
    all_keys = list(stocks_dict.keys())
    # 3. 找到这只股票在列表中的位置，并切片截取它后面的所有代码
    if start_stock in all_keys:
        start_index = all_keys.index(start_stock)
        # 左闭右开切片，保留从 start_index 开始到最后的所有股票
        target_stocks = all_keys[start_index:]
    else:
        print(f"[-] 提示：指定的起始股票 {start_stock} 不在字典中，默认从头开始。")
        target_stocks = all_keys        

    CHOSEN_END_DATE = OUTPUT_END_DATE 
    #for stock_code in target_stocks:
    
    #全部读取的场合
    stock_codes = list(stock_dict.keys())
    for stock_code in stock_codes:
        
        # 转换为字符串，防止原数据是数字类型
        stock_code = str(stock_code)   

        target_stock, board_name = detect_stock_board_and_suffix(stock_code)
        # 🚨 完美写法：如果板块名称不在这个指定的“双创”池子里，直接跳过
        #if board_name not in ("科创板", "创业板"):
        #if board_name not in ("沪市主板", "深市主板"):
        #    continue
            
        stock_name = stock_dict.get(
            stock_code,
            "未知股票"
        )
        # 使用 .upper() 可以同时兼容大写的 'ST'、'*ST' 以及可能误输入的低版本小写 'st'
        if "ST" in stock_name.upper():
            print(f"[-] 过滤风险标的 {stock_code} ({stock_name}) : 触发 ST 特殊处理强剔除机制。")
            continue  # 核心：直接进入下一只股票的循环，不再往下执行下载和指标计算        
    
        # 🤖 核心新增功能测试：在此指定你想截至的历史具体日期 (格式必须为 "YYYY-MM-DD")
        # 如果您想偶尔直接看今天最新的收盘价，请无条件将其【置为 None】(例如: CHOSEN_END_DATE = None)
        #CHOSEN_END_DATE = None  
        #CHOSEN_END_DATE = "2026-07-21"    

        #最后一个交易日初始化
        CHOSEN_END_DATE = OUTPUT_END_DATE 
        if CHOSEN_END_DATE is None:
            CHOSEN_END_DATE = datetime.datetime.now().strftime("%Y-%m-%d")
        
        #print(f"正在查询股票 {target_stock} 在今天 ({CHOSEN_END_DATE}) 或最近交易日的数据...")
        stock_metrics_result = get_stock_metrics_by_calendar(target_stock, CHOSEN_END_DATE)
        # ─── 安全检查：只有当结果不为 None 时才提取数据 ───
        #if stock_metrics_result is not None:
        #    # 这里是原本第 54 行的代码，现在安全了
        #    stock_metrics_actual_date = stock_metrics_result["Actual_Date"]
        #    stock_close = stock_metrics_result["Close"]
        #    
        #    # ... 在这里继续编写您后续的 ATR 或 CDP 计算逻辑 ...
        #    print(f"成功获取数据：实际交易日 {stock_metrics_actual_date}, 收盘价 {stock_close}")
        #
        #else:
        #    # 结果为 None 时触发，防止第 54 行报错中断整个脚本
        #    print(f"⚠️ 无法为 {target_stock} 获取有效的交易日指标数据，已安全跳过该股票。")
        #    # 如果是在 for 循环中，这里可以使用 continue 跳过本次循环
        
        try:
            stock_metrics_actual_date = stock_metrics_result["Actual_Date"]            
            # ... 这里放置你后续需要用到 stock_metrics_actual_date 的处理逻辑 ...
            #print(f"[+] 成功处理: {stock_code}, 日期: {stock_metrics_actual_date}")

        except TypeError:
            # 捕获 NoneType 无法读取的错误
            #print(f"[-] 跳过 {stock_code}: 返回结果为空（可能已退市或下载失败）")
            continue # 核心：直接终止本次循环，进入下一个股票代码
            
        except Exception as e:
            # 捕获其他潜在的未知错误（如键名不存在等）
            #print(f"[-] 异常跳过 {stock_code}: {str(e)}")
            continue
        
        stock_metrics_close_p = stock_metrics_result["Close"]
        stock_metrics_high_p = stock_metrics_result["High"]
        stock_metrics_low_p = stock_metrics_result["Low"]        
        
        CHOSEN_END_DATE = stock_metrics_actual_date       
        
        print(f"🏁 全周期 ATR 自适应量化引擎已启动...")
        if CHOSEN_END_DATE is not None:
            print(f"📡 当前模式：指定历史复盘回测模式 | 精准截至日期锁死为: {CHOSEN_END_DATE}")
        else:
            print(f"📡 当前模式：盘中最新系统时钟模式 | 数据截止点: 伴随当天收盘线动态对齐")

        # 1. 动态生成数据下载的时空切片边界
        now_clock = datetime.datetime.now()
        if CHOSEN_END_DATE is not None:
            target_end_dt = datetime.datetime.strptime(CHOSEN_END_DATE, "%Y-%m-%d")
            start_date_past = target_end_dt - datetime.timedelta(days=400)
            # yfinance下载终点不包当天，所以推后1天
            download_end_dt = target_end_dt + datetime.timedelta(days=1)
        else:
            target_end_dt = now_clock
            start_date_past = target_end_dt - datetime.timedelta(days=400)
            download_end_dt = target_end_dt
        
        # 2. 抓取多日大周期历史日线数据
        print(f"📡 正在调取 【{target_stock} {stock_name}】 交易所底仓K线流数据...")
        df_daily_raw = yf.download(target_stock, start=start_date_past, end=download_end_dt, interval="1d", progress=False, auto_adjust=True, group_by='ticker', session=session)
        
        #print(f"清洗前{df_daily_raw}")
        # 🚨 接入“抗毒”清洗器（直接覆盖）
        df_daily_raw = clean_and_standardize_sh_sz_data(df_daily_raw)
        #print(f"清洗后{df_daily_raw}")
        if df_daily_raw.empty:
            print(f"🚨 错误：未能获取到历史日K线数据，请检查网络或更换标的代码！")
            sys.exit(0)
        
        # 强力剥离多重索引列外壳，绝杀一切维度过载报错
        if isinstance(df_daily_raw.columns, pd.MultiIndex):
            df_daily_raw.columns = df_daily_raw.columns.get_level_values(-1)
        
        ##########
        print("=" * 75)
        print(f"【抢反弹的时候才用的信息，不是抢反弹的场合不用。---开始】")
        base_atr = fetch_dynamic_atr(df_daily_raw.tail(15*5), period_days=5)
        # 如果上市时间太短，或者近期数据全为 NaN，导致无法产出有效 ATR，则优雅跳过
        if base_atr is None or pd.isna(base_atr):
            #print(f"[-] 跳过 {stock_code}: 上市时间太短或数据断流，无法计算有效的 5日 ATR。")
            continue
        #base_atr = CURRENT_ATR_5
        
        # 固定基准测试参数（以概伦电子昨日数据为原型模拟）
        YESTERDAY_CLOSE = stock_metrics_close_p
        YESTERDAY_ATR_5D = base_atr # 假设ATR 1.85 
        BETA_PARAM = 0.382  # 右侧反弹标准：0.382 * 4.4178 = 1.688 元
        POC_1D_NL = 32.75

        # 对应您昨日看板数据：1天NL(低吸支撑)=32.75，1天AL(止损边界)=31.47
        print(
            f"【系统配置】锁定日收盘价: {stock_metrics_close_p:.2f} 元 | 5日ATR: {YESTERDAY_ATR_5D:.4f} 元"
            #f"【系统配置】昨收: {YESTERDAY_CLOSE} 元 | 5日垂直暴跌ATR: {round(YESTERDAY_ATR_5D,4)} 元"
        )
        print(
            f"【战略卡尺】日内恐慌激活线: <= {(YESTERDAY_CLOSE-YESTERDAY_ATR_5D):.2f}元(估算值:锁定日的收盘价-5天的ATR)"
            "\n" + f"            日内恐慌激活线一定要和下面的各个周期的边界值对照后，再做具体划定"
        )
        print(f"【动量卡尺】右侧反弹硬触发阈值(ATR_5D*0.382): >= {(BETA_PARAM * YESTERDAY_ATR_5D):.2f} 元")
        print(f"【抢反弹的时候才用的信息，不是抢反弹的场合不用。---结束】")
        print("=" * 75)
        ##########
        
        # 格式化日期，生成算法循环所需的时间衰减池 date_str 列
        df_daily_raw['date_str'] = df_daily_raw.index.strftime("%Y-%m-%d")

        # 3. 抓取当日高频分时数据
        if CHOSEN_END_DATE is not None:
            # 复盘历史时，抓取指定日当天的 1分钟 极细分时图进行完全还原
            df_intraday_raw = yf.download(target_stock, start=CHOSEN_END_DATE, end=download_end_dt, interval="1m", progress=False, auto_adjust=True, group_by='ticker', session=session)
        else:
            # 实时最新情况，下载当前最新一天的 1分钟 分时
            df_intraday_raw = yf.download(target_stock, period="1d", interval="1m", progress=False, auto_adjust=True, group_by='ticker', session=session)
        
        #print(f"清洗前{df_intraday_raw}")
        # 🚨 接入“抗毒”清洗器（直接覆盖）
        df_intraday_raw = clean_and_standardize_sh_sz_data(df_intraday_raw)
        #print(f"清洗后{df_intraday_raw}")
        #if isinstance(df_intraday_raw.columns, pd.MultiIndex):
        #    df_intraday_raw.columns = df_intraday_raw.columns.get_level_values(-1)
        
        # 【安全防御网】万一 yfinance 因为历史久远查不到当天的 1M 分时图，自动执行单日降维模拟，防引擎崩溃
        if df_intraday_raw.empty:
            print(f"🚨 提示：该截止日期分时图已过期，系统自动触发降维保护，切片日线最后一日数据充当虚拟分时流")
            last_row = df_daily_raw.iloc[-1]
            last_close_val = float(np.array(last_row['Close']).flatten()[0])
            minutes_sim = 240
            sim_closes = last_close_val + np.cumsum(np.random.normal(0, 0.5, minutes_sim))
            sim_closes[100:105] = last_close_val * 0.85
            df_intraday_raw = pd.DataFrame({
                "Close": sim_closes, "High": sim_closes + 0.2, "Low": sim_closes - 0.2,
                "Volume": np.random.randint(1000, 5000, minutes_sim)
            })

        # 提取基准价格，彻底杜绝 Series/ravel 维度报错
        fallback_base_price = float(np.array(df_daily_raw['Close'].iloc[-1]).flatten()[0])

        # 4. 驱动多周期并发扫描核心大循环
        periods_pool = [1, 3, 5, 20, 60, 120, 250]
        results_board = {}
        
        base_atr_14 = fetch_dynamic_atr(df_daily_raw.tail(15*14), period_days=14)
        # 如果上市时间太短，或者近期数据全为 NaN，导致无法产出有效 ATR，则优雅跳过
        if base_atr_14 is None or pd.isna(base_atr_14):
            #print(f"[-] 跳过 {stock_code}: 上市时间太短或数据断流，无法计算有效的 14日 ATR。")
            continue
        print(
            f"【系统配置】锁定日收盘价: {stock_metrics_close_p:.2f} 元 | 14日ATR: {base_atr_14:.4f} 元"
        )
        
        for days in periods_pool:
            if days == 1:
                # 1天短线单日分时：传入对应分时表格，日期池传空，并实时透传用户指定的截止时间
                results_board[days] = execute_all_period_pipeline(
                    target_stock, df_intraday_raw, [], df_period_days=1, base_price=fallback_base_price, end_date_str=CHOSEN_END_DATE, base_atr=base_atr_14
                )
            else:
                # 多日宏观大周期：截取对应天数的日K线切片传入
                df_slice = df_daily_raw.iloc[-days:]
                sub_dates_pool = df_slice["date_str"].tolist()                
                results_board[days] = execute_all_period_pipeline(
                    target_stock, df_slice, sub_dates_pool, df_period_days=days, base_price=fallback_base_price, end_date_str=CHOSEN_END_DATE, base_atr=base_atr_14
                )
                
        # 1. 从结果看板中安全获取 5天、60天、120天 周期的字典数据
        res_5d = results_board[5]
        res_60d = results_board[60]
        res_120d = results_board[120]
        # 2. 从各自周期的返回值中提取对应指标
        # 注意：请将下面的 "final_poc"、"nh_poc"、"true_cdp" 替换为您实际代表 利润/回撤 的键名
        final_poc_5d = res_5d["final_poc"]        # 5天对应的智能审定真POC
        final_poc_60d = res_60d["final_poc"]        # 60天对应的智能审定真POC
        final_poc_120d = res_120d["final_poc"]  # 120天对应的智能审定真POC
        # 3. 将格式化后的数据追加到利润率池中
        profit_margin_pool.append({
            "股票代码": target_stock,
            "股票名称": stock_name,
            "5天短线利润": f"{round((final_poc_5d-stock_metrics_close_p)/stock_metrics_close_p* 100, 2)}%",
            "60日线(季度)利润": f"{round((final_poc_60d-stock_metrics_close_p)/stock_metrics_close_p* 100, 2)}%",
            "120日线(半年)利润": f"{round((final_poc_120d-stock_metrics_close_p)/stock_metrics_close_p* 100, 2)}%"
        })

        # 5. 工业级多周期终判对齐战略总看板打印
        print("\n" + "🛡️"*12 + " 全周期量化终判对齐审计复盘 " + "🛡️"*12)
        for days in periods_pool:
            print(f"【{days}天线周期审计日志】: {results_board[days]['audit_status']}")
            
        log_date_str = CHOSEN_END_DATE if CHOSEN_END_DATE is not None else now_clock.strftime('%Y-%m-%d')
        print("\n" + "🏁" * 15 + f" 【{log_date_str}】全周期量化终判对齐战略总看板 " + "🏁" * 15)        
            
        print(
            f"【{target_stock} {stock_name}】 " + 
            f" 盘中当前最新价 : {stock_metrics_close_p:.2f} 元  (最高: {stock_metrics_high_p:.2f} | 最低: {stock_metrics_low_p:.2f})"
        )
        
        # === 定义股票对象 ===
        stock_info = {
            "股票代码": target_stock,
            "股票名称": stock_name,
            "收盘价": RoundingStyle.ROUND.apply(stock_metrics_close_p),
            "最高价": RoundingStyle.ROUND.apply(stock_metrics_high_p),
            "最低价": RoundingStyle.ROUND.apply(stock_metrics_low_p),
            "14日ATR": base_atr_14,
            "5日ATR": YESTERDAY_ATR_5D,
            "日内恐慌激活线": RoundingStyle.ROUND.apply(stock_metrics_close_p - YESTERDAY_ATR_5D),
            "反弹触发阈值": RoundingStyle.ROUND.apply(0.382 * YESTERDAY_ATR_5D),
        }
        # 写入到excel
        export_cdp_to_excel(periods_pool,results_board,stock_info,CHOSEN_END_DATE)    
        
        # 1. 定义统一的表头（直接写文字，无需任何宽度指定）
        headers = [
            "周期类型",
            "智能审定真POC",
            "中轴(CDP)",
            "止损边界(AL)",
            "低吸支撑(NL)",
            "高抛阻力(NH)",
            "追多边界(AH)",
            "多空净偏值",
            "多空净偏向百分比",
        ]

        # 2. 循环遍历数据池，将每一行存入二维列表中
        table_rows = []
        for days in periods_pool:
            res = results_board[days]
            if days <= 5:
                name_str = f"{days}天短线历史"
            else:
                name_str = (
                    f"20日线(月度)"
                    if days == 20
                    else (
                        f"60日线(季度)"
                        if days == 60
                        else (f"120日线(半年)" if days == 120 else f"250日线(年度)")
                    )
                )

            # 提取并格式化数字（转为浮点数交给 tabulate，它能更智能地对齐小数点）
            table_rows.append(
                [
                    name_str,
                    float(res["final_poc"]),
                    float(res["true_cdp"]),
                    float(res["al_poc"]),
                    float(res["nl_poc"]),
                    float(res["nh_poc"]),
                    float(res["ah_poc"]),
                    float(res["net_bias"]),
                    float(res["net_bias_ratio"]),
                ]
            )

        # 3. 使用 tabulate 打印完美对齐的表格
        # tablefmt="presto" 可以完美还原你原先的“管道符 | ”风格，同时表格线和列宽会自动对齐
        print(
            tabulate(
                table_rows,
                headers=headers,
                tablefmt="presto",  # 紧凑管道符风格，如果想用全网格可以用 "grid"
                numalign="right",  # 数字列自动靠右对齐（金融表格标准，小数点会垂直对齐）
                stralign="left",  # 文本列（周期类型）靠左对齐
                floatfmt=".2f",  # 全局控制所有数字保留2位小数
            )
        )

        # 打印最终结果2. 提取并映射为你需要的格式
        formatted_stock = {
            "stockCode": stock_info["股票代码"],
            "stockName": stock_info["股票名称"],
            "atr5D": stock_info["5日ATR"],
            "atr14D": stock_info["14日ATR"]
        }
        # 打印最终结果3. 追加到总列表中
        stocks_list.append(formatted_stock)  
    
    print(profit_margin_pool)
    #60日线(季度)利润降序排序
    profit_margin_pool.sort(
        key=lambda x: float(x["60日线(季度)利润"].replace("%", "")), 
        reverse=True
    )
    export_profit_pool_to_excel(
        profit_pool=profit_margin_pool,
        end_date=CHOSEN_END_DATE
    )
    
    # 打印最终结果4. 打印最终结果
    #print(stocks_list)
    #for stock in stocks_list:
    #    print(stock)
    # 用 换行符+逗号 拼接标准的 JSON 字符串
    print(",\n ".join(json.dumps(stock, ensure_ascii=False) for stock in stocks_list) )
