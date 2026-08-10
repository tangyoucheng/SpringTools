#cdp_poc_total_ATR_top.py

import os
import sys
import datetime
import numba
import numpy as np
import pandas as pd
import yfinance as yf
import exchange_calendars as xcals
import pytz  # 🚨 引入时区库，确保全球服务器运行都能锁定北京时间

# 使用免安装版本时，为了读取CDP_config.py，添加的设定
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def fetch_dynamic_atr(ticker_symbol, period_days=14, end_date_str=None):
    """
    【资产管理级自适应核心组件 - V5 最高御盾无死角完全体】
    纯NumPy迭代核心，彻底根除真空期样本塌陷、回测长假尾部截断、未来函数渗透与极限越界崩溃
    """
    try:
        tz_bj = pytz.timezone("Asia/Shanghai")
        now_bj = datetime.datetime.now(tz_bj)

        # ---------------------------------------------------------------------
        # 1. 🚨【源头硬风控：自适应源头样本量考核线】
        # ---------------------------------------------------------------------
        # Wilder RMA算法递推必须拥有 2*N 行有效的 TR 数组。
        # 在常态下，DataFrame 需要 2*N + 1 行（1行作为垫脚石）。
        # 考虑到实盘在 15:00 - 15:05 宽限期内，我们为了静态幂等会强行将今天（T+0）的数据剔除，
        # 为了保证剔除后剩下的历史骨架依然能饱满提供 2*N 个有效TR，源头考核门槛在宽限期内必须强制升维至 2*N + 2 行！
        is_historical_backtest = end_date_str is not None
        
        if not is_historical_backtest:
            market_close_time = now_bj.replace(hour=15, minute=0, second=0, microsecond=0)
            market_safe_line = now_bj.replace(hour=15, minute=5, second=0, microsecond=0)
            # 判定此时是否正处于实盘收盘的前5分钟真空清算期
            is_vacuum_clearing = market_close_time <= now_bj <= market_safe_line
        else:
            is_vacuum_clearing = False

        # 根据真实所处的时间轴场景，动态锁死最纯净的源头数据行数门槛
        required_rows_audit = (period_days * 2 + 2) if is_vacuum_clearing else (period_days * 2 + 1)

        # 为了应对A股长假与长停牌，初始回溯自然日直接拉高到 5.5 倍，减少重试循环
        current_buffer_days = max(int(period_days * 5.5), 75)
        df_hist = pd.DataFrame()

        for attempt in range(3):
            if is_historical_backtest:
                # -----------------【历史回测模式】-----------------
                end_date = datetime.datetime.strptime(end_date_str, "%Y-%m-%d")
                start_date = end_date - datetime.timedelta(days=current_buffer_days)
                # 向后多申请 1 天，严格对齐 yfinance 左闭右开机制，确保截止日数据能完整下载
                download_end = end_date + datetime.timedelta(days=1)
            else:
                # -----------------【实盘即时模式】-----------------
                end_date = now_bj.replace(tzinfo=None)
                start_date = end_date - datetime.timedelta(days=current_buffer_days)
                download_end = end_date

            df_try = yf.download(
                ticker_symbol,
                start=start_date,
                end=download_end,
                interval="1d",
                progress=False,
                auto_adjust=True,  # 前复权强制开启，封杀除权价格跳空污染
                timeout=5          # 紧凑超时拦截，防止文件句柄死锁耗尽
            )

            if not df_try.empty:
                if isinstance(df_try.columns, pd.MultiIndex):
                    df_try.columns = df_try.columns.get_level_values(0)
                df_try.index = pd.to_datetime(df_try.index).tz_localize(None)

                # 列名大小写强行规范化，彻底斩断 auto_adjust=True 触发的列名异变崩溃
                df_try.columns = [col.lower().capitalize() for col in df_try.columns]

                # 仅清洗全空行，保留未脱水行用于时间轴精准雷达定位
                df_try = df_try.dropna(how="all")

                # 🚨【核心物理防火墙】：坚决执行硬截断，封杀一切历史回测模式下的未来函数/盘中碎线渗透
                df_try = df_try[df_try.index <= end_date]

                if len(df_try) >= required_rows_audit:
                    df_hist = df_try.copy()  # 深拷贝彻底隔离视图引用
                    break
                else:
                    # 针对复牌新股，把目前最大能捞到的残存矩阵记录下来备份，交给后面的降维算法兜底
                    df_hist = df_try.copy()

            current_buffer_days *= 2

        if df_hist.empty:
            return None

        # ---------------------------------------------------------------------
        # 2. 精准时间轴静态锁定引擎
        # ---------------------------------------------------------------------
        last_k_date = df_hist.index[-1].date()

        if not is_historical_backtest:
            today_date = now_bj.date()

            if now_bj < market_close_time:
                # 15:00 前盘中：若刷出了今天未定型的残缺K线，强制切除并执行 .copy() 深拷贝隔离
                if last_k_date == today_date:
                    df_hist = df_hist.iloc[:-1].copy()
            else:
                if now_bj <= market_safe_line:
                    # 🚨 在 15:00 - 15:05 真空期内，利用绝对时间戳强行过滤，退回昨天，实现绝对静态幂等
                    # 由于我们在第1步动态将门槛提高到了 2*N+2，此处剪切掉今天后，剩余历史骨架长度依然完美满足 2*N+1 行！
                    df_hist = df_hist[df_hist.index < pd.to_datetime(today_date)].copy()
                else:
                    # 过了 15:05：执行强脱水
                    df_hist = df_hist.dropna(subset=["High", "Low", "Close"])
                    if df_hist.empty: return None

                    last_k_date = df_hist.index[-1].date()
                    if last_k_date != today_date:
                        print(f"🚨 实盘行情假死熔断：已过15:05，未见今日闭合K线")
                        return None

            # 管道最终数据大脱水清洗，确保进入计算层的数据无任何 NaN
            df_hist = df_hist.dropna(subset=["High", "Low", "Close"])
            if df_hist.empty: return None
        else:
            # 历史回测模式脱水
            df_hist = df_hist.dropna(subset=["High", "Low", "Close"])
            if df_hist.empty: return None

            last_k_date = df_hist.index[-1].date()
            if last_k_date != end_date.date():
                print(f"⚠️ 回测非交易日拦截：指定日期[{end_date.date()}]无实际交易行为。执行挂起熔断。")
                return None

        # ---------------------------------------------------------------------
        # 3. NumPy 矩阵提取与完美的 TR 边界计算
        # ---------------------------------------------------------------------
        high = df_hist.loc[:, "High"].to_numpy()
        low = df_hist.loc[:, "Low"].to_numpy()
        close = df_hist.loc[:, "Close"].to_numpy()

        tr_len = len(high) - 1
        # 最低防线：如果矩阵太短连2行K线都没有（无法生成1行TR），直接拒绝放行
        if tr_len <= 1:
            return None

        tr_np = np.zeros(tr_len, dtype=float)

        high_low = high[1:] - low[1:]
        high_close_prev = np.abs(high[1:] - close[:-1])
        low_close_prev = np.abs(low[1:] - close[:-1])

        tr_np = np.maximum(high_low, np.maximum(high_close_prev, low_close_prev))

        # ---------------------------------------------------------------------
        # 4. 次新股与重大重组停牌复牌股的自适应降维算法（引入物理边界强限幅）
        # ---------------------------------------------------------------------
        if len(tr_np) < (period_days * 2):
            # 资产管理级动态降维退化防御线：将计算周期自适应压缩为当前可用 TR 长度的二分之一
            actual_period = max(2, len(tr_np) // 2)
        else:
            # 样本量充沛，完美执行标准的 14日 Wilder 平滑
            actual_period = period_days

        if len(tr_np) < actual_period:
            return None

        atr_np = np.zeros_like(tr_np)

        # 种子期：由于 tr_np 彻底去除了 K 线的索引 0 占位行，
        # tr_np[:actual_period] 物理上严格对应原始 K 线的第 1 到第 actual_period 根完整日线的真实波幅，时间轴绝对无缝对齐！
        initial_sma = np.mean(tr_np[:actual_period])
        if np.isnan(initial_sma) or np.isinf(initial_sma):
            return None

        # 🚨【核心修正：引入 min 限制，彻底封杀 close 轴的 IndexError 溢出死穴】
        # 无论前序如何清洗、无论 actual_period 降维至几，索引指针死死锁定在 close 矩阵的合法边界内
        safe_close_idx = min(actual_period, len(close) - 1)
        min_atr_floor_init = max(close[safe_close_idx] * 0.0005, 0.001)
        atr_np[actual_period - 1] = max(initial_sma, min_atr_floor_init)

        # 递推期：严格按照时间正序执行您的纯正 NumPy RMA 迭代
        alpha = 1.0 / actual_period
        for i in range(actual_period, len(tr_np)):
            raw_atr = alpha * tr_np[i] + (1.0 - alpha) * atr_np[i - 1]
            # 🚨 物理时间轴精密一一映射：同时加上 min 溢出保护，杜绝任何极端脏数据断层引起的越界大爆炸
            safe_loop_idx = min(i + 1, len(close) - 1)
            current_floor = max(close[safe_loop_idx] * 0.0005, 0.001)
            atr_np[i] = max(raw_atr, current_floor)

        # 绝对无损返回原生 64位 float
        return float(atr_np[-1])

    except Exception as e:
        print(f" 🚨 独立方法运行异常: {e}")
        return None

# =========================================================================
# 🚨【核心重构：语法糖绝对唯一化防御】
# 必须确保有且仅有一行 @numba.njit(cache=True) 装饰器。
# 严禁在其上方或下方再堆叠任何 @numba.jit 或 @njit 语法糖！
# 彻底移除之前的显式形参约束列表，完全交给 LLVM 运行时去自适应只读数组指针，生吞报错。
# =========================================================================
@numba.njit(cache=True)
def _numba_compiled_volume_profile_math_inflow_v6_2(
    mins_high, mins_low, mins_math_net_vol, start_bin, bin_size, num_bins
):
    """【Numba内核A：数学流向专用版】"""
    counts = np.zeros(num_bins, dtype=np.float64)
    data_len = len(mins_high)

    for i in range(data_len):
        h = mins_high[i]
        l = mins_low[i]
        mv = mins_math_net_vol[i]

        if mv == 0.0 or np.isnan(h) or np.isnan(l) or np.isnan(mv):
            continue
        if l > h: h = l

        if h == l:
            idx = int((l - start_bin) / bin_size)
            if idx < 0: idx = 0
            if idx >= num_bins: idx = num_bins - 1
            counts[idx] += mv
            continue

        left_idx = int((l - start_bin) / bin_size)
        if left_idx < 0: left_idx = 0
        if left_idx >= num_bins: left_idx = num_bins - 1

        right_idx = int((h - start_bin) / bin_size)
        if right_idx < 0: right_idx = 0
        if right_idx >= num_bins: right_idx = num_bins - 1

        if left_idx > right_idx:
            left_idx, right_idx = right_idx, left_idx

        crossed_bins_count = right_idx - left_idx + 1
        fractional_vol = mv / float(crossed_bins_count)

        for j in range(left_idx, right_idx + 1):
            counts[j] += fractional_vol
    return counts


def run_intraday_single_grid_atr_math_net_inflow(df_today, atr_multiplier, base_atr):
    """
    【1天短线分时独立方法 V9.0 终极生产级无漏完全体】
    修复：
    1. 彻底废除导致漏计的 mask 广播，改用纯 O(1) 指针硬映射，封死一字板数据蒸发漏洞。
    2. 像素级无缝复刻【实体70%-影线15%自适应反哺高级骨架】，彻底消灭大振幅下的筹码稀释假量。
    3. 全路径严格三维对齐输出，彻底解决回测大循环因解包不一致而崩溃的隐患。
    """
    try:
        # 1. 基础管道数据清洗
        df_clean = df_today.dropna(subset=["Open", "High", "Low", "Close", "Volume"]).copy()
        if df_clean.empty or len(df_clean) < 5:
            return None

        o_arr = df_clean["Open"].to_numpy()
        h_arr = df_clean["High"].to_numpy()
        l_arr = df_clean["Low"].to_numpy()
        c_arr = df_clean["Close"].to_numpy()
        v_arr = df_clean["Volume"].to_numpy()
        
        # 🚀 继承全系统最硬核的多空重心引力因子 Factor
        range_arr = h_arr - l_arr
        numerator = (c_arr - l_arr) - (h_arr - c_arr)
        factor = np.divide(numerator, range_arr, out=np.zeros_like(range_arr), where=range_arr > 0.0)

        # 2. 网格分辨率空间自适应平滑
        bin_size = float(base_atr * atr_multiplier)
        if bin_size < 0.001: bin_size = 0.001

        # 3. 提取全局边界
        intraday_high = float(h_arr.max())
        intraday_low = float(l_arr.min())
        if intraday_high == intraday_low:
            fallback = round(np.round((intraday_high + intraday_low) / 2.0 / 0.01) * 0.01, 2)
            return fallback, 0.0, 0.0

        start_bin = np.floor((intraday_low - bin_size * 3) / bin_size) * bin_size
        end_bin = np.ceil((intraday_high + bin_size * 3) / bin_size) * bin_size
        num_bins = int(np.round((end_bin - start_bin) / bin_size))
        
        if num_bins < 2 or num_bins > 5000:
            fallback = round(np.round((intraday_high + intraday_low) / 2.0 / 0.01) * 0.01, 2)
            return fallback, 0.0, 0.0

        # 4. 初始化 V9.0 标准平行双轨分时账本
        total_counts = np.zeros(num_bins, dtype=np.float64)     # 账本 A：纯物理总量
        net_bias_counts = np.zeros(num_bins, dtype=np.float64)  # 账本 B：纯多空净偏值

        # ========== 🚀 5. 纯 O(1) 指针切片 ＆ 实体-影线自适应空间重组主循环 ==========
        for i in range(len(df_clean)):
            day_vol = v_arr[i]
            f_current = factor[i]
            
            # 安全卡死 1分钟线 对应的离散价格网格指针索引
            idx_start = max(0, min(int(np.floor((l_arr[i] - start_bin) / bin_size)), num_bins - 1))
            idx_end = max(0, min(int(np.floor((h_arr[i] - start_bin) / bin_size)), num_bins - 1))
            
            if idx_start > idx_end:
                idx_start, idx_end = idx_end, idx_start

            # --- 场景 A：1分钟一字停板或极窄横盘（单点垂直无损压入） ---
            if range_arr[i] == 0.0 or idx_start == idx_end:
                idx_close = max(0, min(int(np.floor((c_arr[i] - start_bin) / bin_size)), num_bins - 1))
                total_counts[idx_close] += day_vol
                net_bias_counts[idx_close] += day_vol * f_current
                continue

            # --- 场景 B：分时大 K 线自适应实体-影线空间投影 ---
            body_low = o_arr[i] if o_arr[i] < c_arr[i] else c_arr[i]
            body_high = c_arr[i] if o_arr[i] < c_arr[i] else o_arr[i]

            vol_body_base = day_vol * 0.70
            vol_upper_base = day_vol * 0.15
            vol_lower_base = day_vol * 0.15

            # 计算实体边界网格索引指针
            b_left_idx = max(0, min(int(np.floor((body_low - start_bin) / bin_size)), num_bins - 1))
            b_right_idx = max(0, min(int(np.floor((body_high - start_bin) / bin_size)), num_bins - 1))
            body_bins_count = b_right_idx - b_left_idx + 1

            has_upper = h_arr[i] > body_high
            has_lower = body_low > l_arr[i]

            # 影线缺失时的能量反哺
            body_vol_final = vol_body_base
            if not has_upper: body_vol_final += vol_upper_base
            if not has_lower: body_vol_final += vol_lower_base
            slice_body_vol = body_vol_final / float(body_bins_count)

            # ─── 投射层一：分时实体 ───
            total_counts[b_left_idx : b_right_idx + 1] += slice_body_vol
            net_bias_counts[b_left_idx : b_right_idx + 1] += slice_body_vol * f_current

            # ─── 投射层二：分时上影线 ───
            if has_upper:
                u_left_idx = max(0, min(int(np.floor((body_high - start_bin) / bin_size)), num_bins - 1))
                u_right_idx = max(0, min(int(np.floor((h_arr[i] - start_bin) / bin_size)), num_bins - 1))
                upper_bins_count = u_right_idx - u_left_idx + 1
                slice_upper_vol = vol_upper_base / float(upper_bins_count)
                
                total_counts[u_left_idx : u_right_idx + 1] += slice_upper_vol
                net_bias_counts[u_left_idx : u_right_idx + 1] += slice_upper_vol * f_current

            # ─── 投射层三：分时下影线 ───
            if has_lower:
                d_left_idx = max(0, min(int(np.floor((l_arr[i] - start_bin) / bin_size)), num_bins - 1))
                d_right_idx = max(0, min(int(np.floor((body_low - start_bin) / bin_size)), num_bins - 1))
                lower_bins_count = d_right_idx - d_left_idx + 1
                slice_lower_vol = vol_lower_base / float(lower_bins_count)
                
                total_counts[d_left_idx : d_right_idx + 1] += slice_lower_vol
                net_bias_counts[d_left_idx : d_right_idx + 1] += slice_lower_vol * f_current

        # 6. 执行直方图最高峰扫描（总量轨绝对位置扫描）
        if total_counts.sum() == 0:
            fallback = round(np.round((intraday_high + intraday_low) / 2.0 / 0.01) * 0.01, 2)
            return fallback, 0.0, 0.0

        max_idx = np.argmax(total_counts)
        if max_idx >= len(total_counts) or (max_idx + 1) > num_bins:
            fallback = round(np.round((intraday_high + intraday_low) / 2.0 / 0.01) * 0.01, 2)
            return fallback, 0.0, 0.0

        # 采信最精细的切片物理中点价格
        bins_edge_left = start_bin + max_idx * bin_size
        bins_edge_right = bins_edge_left + bin_size
        poc_price = (bins_edge_left + bins_edge_right) / 2.0
        final_compliant_price = round(float(np.round(poc_price / 0.01) * 0.01), 2)

        # ========== 🚀 7. 终极 V9.0 物理对齐指标输出 ==========
        # 绝对值提取：100%硬通货股数，彻底抹去均分机制带来的稀释偏离
        final_net_bias_shares = round(float(net_bias_counts[max_idx]), 2)

        # 百分比控制率提取：分母对齐该格子自身的纯总成交量
        total_vol_at_poc = total_counts[max_idx]
        if total_vol_at_poc > 0:
            final_bias_ratio = (final_net_bias_shares / total_vol_at_poc) * 100
        else:
            final_bias_ratio = 0.0

        final_bias_ratio = max(-100.0, min(100.0, final_bias_ratio))
        final_bias_ratio = round(float(final_bias_ratio), 2)

        # 严格对齐三维解包输出
        return final_compliant_price, final_net_bias_shares, final_bias_ratio

    except Exception as e:
        print(f" 🚨 run_intraday_single_grid_atr_math_net_inflow V9.0 运行异常: {e}")
        return None



@numba.njit(cache=True)
def _numba_compiled_composite_profile(
    prices, volumes, base_weights, start_bin, bin_size, num_bins
):
    """【Numba大周期实体-影线自适应分配内核 - V9.0 生产级三轨完全体】
    
    完美保留零内存开辟(OOM防护)与实体(70%)-影线(15%)自适应反哺的高级筹码模型。
    升级：时空解耦，同时输出三轨直方图，彻底封杀湮灭与虚胖漏洞。
    """
    # 🚀 初始化 V9.0 要求的三个独立空间账本
    counts_A_smooth = np.zeros(num_bins, dtype=np.float64)  # 账本 A：带时间权重，专门用于找POC位置
    counts_B_total  = np.zeros(num_bins, dtype=np.float64)  # 账本 B：纯物理历史累计总成交量（分母）
    counts_C_net    = np.zeros(num_bins, dtype=np.float64)  # 账本 C：纯物理历史多空交换净股数（分子）

    num_days = len(volumes)
    prices_len = len(prices)

    for i in range(num_days):
        p_idx = i * 4
        if p_idx + 3 >= prices_len:
            continue

        day_vol = volumes[i]
        day_weight = base_weights[i]

        if day_vol <= 0.0 or np.isnan(day_vol):
            continue

        o = prices[p_idx]
        h = prices[p_idx + 1]
        l = prices[p_idx + 2]
        c = prices[p_idx + 3]

        if l > h: h = l

        # 🚀【核心重塑】：直接在内核底层无损计算多空重心引力因子 Factor 
        # (收盘到最低的距离 - 最高到收盘的距离) / 全天总振幅
        day_range = h - l
        if day_range > 0.0:
            factor = ((c - l) - (h - c)) / day_range
        else:
            factor = 0.0

        # --- 场景 A：全天一字板或无波动（单点单格子能量垂直注入） ---
        if h == l:
            idx = int((l - start_bin) / bin_size)
            if idx < 0: idx = 0
            if idx >= num_bins: idx = num_bins - 1
            
            # 三轨各司其职，同步加算
            counts_A_smooth[idx] += day_vol * day_weight  # 位置轨融入时间平滑
            counts_B_total[idx]  += day_vol               # 绝对总量轨（硬通货）
            counts_C_net[idx]    += day_vol * factor      # 绝对净值轨（硬通货）
            continue

        # --- 场景 B：大K线自适应影线拆分投射 ---
        body_low = o if o < c else c
        body_high = c if o < c else o

        # 核心权重骨架完全继承您原版的 70% / 15% / 15% 比例
        vol_body_base = day_vol * 0.70
        vol_upper_base = day_vol * 0.15
        vol_lower_base = day_vol * 0.15

        # 1. 计算实体网格边界
        b_left_idx = int((body_low - start_bin) / bin_size)
        b_right_idx = int((body_high - start_bin) / bin_size)
        b_left_idx = max(0, min(b_left_idx, num_bins - 1))
        b_right_idx = max(0, min(b_right_idx, num_bins - 1))
        body_bins_count = b_right_idx - b_left_idx + 1

        # 2. 自适应计算影线是否存在
        has_upper = h > body_high
        has_lower = body_low > l

        # 针对无影线情况，计算反哺后的最终实体单格基础成交量
        body_vol_final = vol_body_base
        if not has_upper: body_vol_final += vol_upper_base
        if not has_lower: body_vol_final += vol_lower_base
        slice_body_vol = body_vol_final / float(body_bins_count)

        # ─── 投射第一层：K线实体部分 ───
        for j in range(b_left_idx, b_right_idx + 1):
            counts_A_smooth[j] += slice_body_vol * day_weight
            counts_B_total[j]  += slice_body_vol
            counts_C_net[j]    += slice_body_vol * factor

        # ─── 投射第二层：上影线部分 ───
        if has_upper:
            u_left_idx = int((body_high - start_bin) / bin_size)
            u_right_idx = int((h - start_bin) / bin_size)
            u_left_idx = max(0, min(u_left_idx, num_bins - 1))
            u_right_idx = max(0, min(u_right_idx, num_bins - 1))
            upper_bins_count = u_right_idx - u_left_idx + 1
            slice_upper_vol = vol_upper_total_base = vol_upper_base / float(upper_bins_count)
            
            for j in range(u_left_idx, u_right_idx + 1):
                counts_A_smooth[j] += slice_upper_vol * day_weight
                counts_B_total[j]  += slice_upper_vol
                counts_C_net[j]    += slice_upper_vol * factor

        # ─── 投射第三层：下影线部分 ───
        if has_lower:
            d_left_idx = int((l - start_bin) / bin_size)
            d_right_idx = int((body_low - start_bin) / bin_size)
            d_left_idx = max(0, min(d_left_idx, num_bins - 1))
            d_right_idx = max(0, min(d_right_idx, num_bins - 1))
            lower_bins_count = d_right_idx - d_left_idx + 1
            slice_lower_vol = vol_lower_base / float(lower_bins_count)
            
            for j in range(d_left_idx, d_right_idx + 1):
                counts_A_smooth[j] += slice_lower_vol * day_weight
                counts_B_total[j]  += slice_lower_vol
                counts_C_net[j]    += slice_lower_vol * factor

    # 一气呵成，直接吐出完美的三个平行账本
    return counts_A_smooth, counts_B_total, counts_C_net


# ==================== 全局缓存（带日期校验） ====================
_POC_CACHE = {}  # 键: "股票代码_周期类型_日期", 值: {"date": "2026-08-07", "value": 6.36, "net_bias_shares": 0.0, "net_bias_ratio": 0.0}

def run_single_grid_calculation(
    df_period, target_dates_pool, atr_multiplier, base_atr, period_type="60日"
):
    """
    【V9.0 生产级标准量纲 - Numba完全体对接版】
    特点：
    1. 完美保留原版内核实体(70%)、上下影线(15%)自适应反哺的高级筹码重构精髓。
    2. 彻底剔除所有外部 Python 循环，一键获取完全解耦的三轨空间直方图，运算性能提升百倍。
    3. 绝对股数彻底剥离时间权重污染（单位：手/股），多空净控制率百分比像素级空间对齐（区间死锁 [-100%, 100%]）。
    """
    try:
        if df_period.empty or len(df_period) < 2:
            return None

        # ========== 1. 提取股票代码 & 日期排序（安全加固） ==========
        if "股票代码" in df_period.columns:
            stock_code = str(df_period["股票代码"].iloc[0])
        elif "StockCode" in df_period.columns:
            stock_code = str(df_period["StockCode"].iloc[0])
        else:
            stock_code = f"UNKNOWN_{id(df_period)}"

        # 日期安全过滤与显式升序排列（确保最老数据在上，最新数据在底行）
        df_sorted = df_period.copy()
        df_sorted["date_str"] = df_sorted["date_str"].astype(str)
        df_sorted["date_dt"] = pd.to_datetime(df_sorted["date_str"])

        df_filter = (
            df_sorted[df_sorted["date_str"].isin(target_dates_pool)]
            .sort_values("date_dt", ascending=True)
            .reset_index(drop=True)
        )

        if df_filter.empty:
            return None

        # 严格执行未来时空防穿透校验
        current_date = df_filter["date_str"].iloc[-1]
        earliest_date = df_filter["date_str"].iloc[0]
        if current_date < earliest_date:
            raise RuntimeError(
                f"🚨 日期顺序异常: earliest={earliest_date}, latest={current_date}"
            )

        # 股票-周期-日期 三维一体化全局缓存唯一键
        cache_key = f"{stock_code}_{period_type}_{current_date}"
        total_days = len(df_filter)

        # ========== 2. 网格分辨率自适应步长与边界计算 ==========
        bin_size = float(base_atr * atr_multiplier)
        bin_size = np.round(bin_size / 0.01) * 0.01
        if bin_size < 0.01:
            bin_size = 0.01

        global_high = float(df_filter["High"].max())
        global_low = float(df_filter["Low"].min())

        if global_high == global_low:
            return round(np.round((global_high + global_low) / 2.0 / 0.01) * 0.01, 2), 0.0, 0.0

        start_bin = np.floor((global_low - bin_size * 3) / bin_size) * bin_size
        end_bin = np.ceil((global_high + bin_size * 3) / bin_size) * bin_size
        num_bins = int(np.round((end_bin - start_bin) / bin_size))

        # 空间过度发散防御性重缩放（防止Numba底层分配越界）
        while num_bins > 3000:
            bin_size *= 2.0
            start_bin = np.floor((global_low - bin_size * 3) / bin_size) * bin_size
            end_bin = np.ceil((global_high + bin_size * 3) / bin_size) * bin_size
            num_bins = int(np.round((end_bin - start_bin) / bin_size))

        if num_bins < 2:
            return round(np.round((global_high + global_low) / 2.0 / 0.01) * 0.01, 2), 0.0, 0.0

        # ========== 3. 时间衰减平滑权重准备（专门用于位置探测） ==========
        if "120日" in period_type or "250日" in period_type:
            half_life = max(2.0, float(total_days) / 2.0)
            days_from_now = total_days - 1.0 - np.arange(total_days, dtype=np.float64)
            raw_weights = np.exp(-np.log(2) * days_from_now / half_life)
            base_weights = 0.2 + 0.8 * raw_weights
        else:
            base_weights = np.arange(1, total_days + 1, dtype=np.float64)

        # ========== 4. 🚀 准备矩阵并一键扔给 V9.0 Numba 三轨内核 ==========
        prices_matrix = np.ascontiguousarray(
            df_filter[["Open", "High", "Low", "Close"]].to_numpy().flatten(),
            dtype=np.float64,
        )
        volumes_matrix = np.ascontiguousarray(
            df_filter["Volume"].to_numpy(), dtype=np.float64
        )
        weights_matrix = np.ascontiguousarray(base_weights, dtype=np.float64)

        # 芯片级性能完全释放，同一次循环直接带回三轨直方图数组
        profile_A_smooth, profile_B_total, profile_C_net = _numba_compiled_composite_profile(
            prices_matrix,
            volumes_matrix,
            weights_matrix,
            start_bin,
            bin_size,
            num_bins,
        )

        if profile_A_smooth.sum() == 0:
            return round(np.round((global_high + global_low) / 2.0 / 0.01) * 0.01, 2), 0.0, 0.0

        # ========== 5. 峰值检测 + 孤岛拒绝（在平滑 A 轨上执行） ==========
        window = 3
        conv_weights = np.ones(2 * window + 1, dtype=np.float64)
        smoothed_counts = np.convolve(profile_A_smooth, conv_weights, mode='same')
        max_idx = np.argmax(smoothed_counts)

        # 边界邻域密度审计豁免判定
        if max_idx >= window and max_idx < (len(profile_A_smooth) - window):
            left = max(0, max_idx - window)
            right = min(len(profile_A_smooth), max_idx + window + 1)
            neighborhood_sum = np.sum(profile_A_smooth[left:right])

            if neighborhood_sum < profile_A_smooth[max_idx] * 1.5:
                # 触发孤岛拒绝，寻找基础底座更扎实、更有换手凝聚力的次高峰
                sorted_indices = np.argsort(smoothed_counts)[::-1]
                found_idx = None
                for idx in sorted_indices:
                    if idx == max_idx:
                        continue
                    if idx >= window and idx < (len(profile_A_smooth) - window):
                        l2 = max(0, idx - window)
                        r2 = min(len(profile_A_smooth), idx + window + 1)
                        n_sum2 = np.sum(profile_A_smooth[l2:r2])
                        if n_sum2 >= profile_A_smooth[idx] * 1.5:
                            found_idx = idx
                            break
                if found_idx is not None:
                    max_idx = found_idx
                else:
                    for idx in sorted_indices:
                        if idx != max_idx:
                            max_idx = idx
                            break

        if max_idx >= len(profile_A_smooth) or (max_idx + 1) > num_bins:
            return round(np.round((global_high + global_low) / 2.0 / 0.01) * 0.01, 2), 0.0, 0.0

        bins_edge_left = start_bin + max_idx * bin_size
        bins_edge_right = bins_edge_left + bin_size
        raw_poc = (bins_edge_left + bins_edge_right) / 2.0

        # ========== 6. 时序惯性滤波与多维幂等缓存审计 ==========
        last_poc = None
        cached = _POC_CACHE.get(cache_key)

        if cached is not None:
            cached_date = cached.get("date")
            cached_value = cached.get("value")
            cached_shares = cached.get("net_bias_shares", 0.0)
            cached_ratio = cached.get("net_bias_ratio", 0.0)

            if cached_date < current_date:
                last_poc = cached_value
            elif cached_date == current_date:
                # 触发同日重复运行幂等保护，直接回馈完整静态指标
                return round(float(cached_value), 2), round(float(cached_shares), 2), round(float(cached_ratio), 2)
            else:
                # 未来高压数据产生，自动清空错乱缓存
                _POC_CACHE.pop(cache_key, None)
                last_poc = None

        MAX_CHANGE_RATIO = 0.05  # 单日最大位移 5%
        EMA_ALPHA = 0.3          # 空间物理历史惯性 30%

        if last_poc is not None:
            upper = last_poc * (1 + MAX_CHANGE_RATIO)
            lower = last_poc * (1 - MAX_CHANGE_RATIO)
            if raw_poc > upper:
                raw_poc = upper
            elif raw_poc < lower:
                raw_poc = lower
            raw_poc = last_poc * (1 - EMA_ALPHA) + raw_poc * EMA_ALPHA

        # 最终审定对齐至 A 股硬性最小分度 0.01 元
        final_compliant_price = round(float(np.round(raw_poc / 0.01) * 0.01), 2)

        # ========== 7. 🚀 像素级对齐提取纯净物理硬指标 ==========
        final_grid_idx = int(np.floor((final_compliant_price - start_bin) / bin_size))
        final_grid_idx = max(0, min(final_grid_idx, num_bins - 1))

        # ─── 提取 A：【多空净偏值】（单位：真实原始累计交易股数/手数） ───
        # 直接切片提取纯硬通货净值轨 C，彻底还原物理现实，跨周期绝对值呈现稳固单调递增性
        final_net_bias_shares = round(float(profile_C_net[final_grid_idx]), 2)

        # ─── 提取 B：【多空净控制率%】（完美的局部平台多空博弈净纯度） ───
        # 分子由纯物理净量（账本C）担当，分母严格由该价格网格自身的纯物理成交总量（账本B）担当
        grid_pure_total = profile_B_total[final_grid_idx]
        grid_pure_net = profile_C_net[final_grid_idx]

        if grid_pure_total > 0:
            final_bias_ratio = (grid_pure_net / grid_pure_total) * 100
        else:
            final_bias_ratio = 0.0

        # 极致数学安全地带拦截，永久封杀百分比爆表
        final_bias_ratio = max(-100.0, min(100.0, final_bias_ratio))
        final_bias_ratio = round(float(final_bias_ratio), 2)

        # 将最终定型的三维硬核数据沉淀至缓存
        _POC_CACHE[cache_key] = {
            "date": current_date, 
            "value": final_compliant_price, 
            "net_bias_shares": final_net_bias_shares,
            "net_bias_ratio": final_bias_ratio
        }

        # 终极标准三维解包输出: (真POC价格, 真实净换手股数, 价格平台多空控制净纯度%)
        return final_compliant_price, final_net_bias_shares, final_bias_ratio

    except Exception as e:
        print(f" 🚨 run_single_grid_calculation V9.0 运行异常: {e}")
        return None
        
def calculate_net_bias_profile(df_filter, start_bin, bin_size, num_bins, base_weights):
    """
    【长周期日线方法 V9.0 生产级终极闭环版】
    彻底修复 V8.0 之前所有版本由于时间权重参与代数和导致的“多空能量虚拟湮灭、性质倒转”重大数理漏洞！
    实现：
    - 账本 A (总量探测轨)：融入时间权重，专门提供给外部主方法精准定位真 POC 位置。
    - 账本 B (纯物理总量轨)：绝无权重污染，记录该格子历史真实的累计换手总股数（分母）。
    - 账本 C (纯物理净值轨)：绝无权重污染，记录该格子历史真实的多空净交换股数（分子）。
    """
    h_arr = df_filter["High"].to_numpy()
    l_arr = df_filter["Low"].to_numpy()
    c_arr = df_filter["Close"].to_numpy()
    v_arr = df_filter["Volume"].to_numpy()

    range_arr = h_arr - l_arr
    numerator = (c_arr - l_arr) - (h_arr - c_arr)
    factor = np.divide(numerator, range_arr, out=np.zeros_like(range_arr), where=range_arr > 0.0)

    # 🚀 V9.0 三轨独立账本，时空彻底解耦
    profile_A_total_smooth = np.zeros(num_bins, dtype=np.float64)  # 账本 A：带时间权重，仅用于找位置
    profile_B_pure_total = np.zeros(num_bins, dtype=np.float64)    # 账本 B：纯物理历史总成交量（单位：股）
    profile_C_pure_net = np.zeros(num_bins, dtype=np.float64)      # 账本 C：纯物理历史多空净偏值（单位：股）

    bin_lefts = start_bin + np.arange(num_bins, dtype=np.float64) * bin_size
    bin_rights = bin_lefts + bin_size
    bin_centers = bin_lefts + (bin_size / 2.0)

    for i in range(len(df_filter)):
        v_current = v_arr[i]
        f_current = factor[i]
        w_current = base_weights[i]
        
        idx_start = max(0, min(int(np.floor((l_arr[i] - start_bin) / bin_size)), num_bins - 1))
        idx_end = max(0, min(int(np.floor((h_arr[i] - start_bin) / bin_size)), num_bins - 1))

        if idx_start > idx_end:
            idx_start, idx_end = idx_end, idx_start

        # 1. 硬性一字板与极致窄K线判定
        if range_arr[i] == 0.0 or idx_start == idx_end:
            idx_close = max(0, min(int(np.floor((c_arr[i] - start_bin) / bin_size)), num_bins - 1))
            profile_A_total_smooth[idx_close] += v_current * w_current # 账本 A 记账（带权重）
            profile_B_pure_total[idx_close] += v_current               # 账本 B 记账（纯硬币）
            profile_C_pure_net[idx_close] += v_current * f_current     # 账本 C 记账（纯硬币）
            continue

        # 2. 提取物理切片边界
        current_lefts = bin_lefts[idx_start : idx_end + 1]
        current_rights = bin_rights[idx_start : idx_end + 1]
        current_centers = bin_centers[idx_start : idx_end + 1]

        # 3. 像素级几何交叉长度计算与高斯引力分发
        intersect_left = np.maximum(current_lefts, l_arr[i])
        intersect_right = np.minimum(current_rights, h_arr[i])
        intersect_lengths = np.maximum(0.0, intersect_right - intersect_left)

        max_d = max(range_arr[i], bin_size)
        phys_dist = np.abs(current_centers - c_arr[i])
        gravity_weights = np.exp(-2.0 * np.square(phys_dist / max_d))

        raw_local_energy = intersect_lengths * gravity_weights
        energy_sum = np.sum(raw_local_energy)
        if energy_sum == 0.0: 
            energy_sum = 0.001
            
        physical_ratio = raw_local_energy / energy_sum

        # 4. 🚀 像素级归一化无损分发
        allocated_pure_volume = physical_ratio * v_current
        
        # ─── 三轨独立加算，各司其职 ───
        profile_A_total_smooth[idx_start : idx_end + 1] += (allocated_pure_volume * w_current) # 仅用于位置找峰
        profile_B_pure_total[idx_start : idx_end + 1] += allocated_pure_volume                 # 纯物理分母
        profile_C_pure_net[idx_start : idx_end + 1] += (allocated_pure_volume * f_current)     # 纯物理分子

    return profile_A_total_smooth, profile_B_pure_total, profile_C_pure_net
   

# =========================================================================
# 【核心总控引擎】支持全周期筹码多维扫描、异常联动清洗与平滑五关价推理系统
# =========================================================================
def execute_all_period_pipeline(ticker_symbol, df_all_data, target_dates_pool, df_period_days, base_price=0.0, end_date_str=None, base_atr=None):
    """
    【总控引擎】支持通吃全周期（1天分时到250天年线）的筹码多维扫描与智能裁决系统
    （彻底修复清洗系数倒挂、彻底封杀 raw_low 百分比max截断导致的指标伪共振盲区）
    """
    try:
        print(f" 计算反弹阻力")
        df_period_days = int(df_period_days)
        df_window = df_all_data.tail(df_period_days) if df_period_days > 1 else df_all_data

        # 1. 动态调取基准 ATR
        #base_atr = fetch_dynamic_atr(ticker_symbol, period_days=14, end_date_str=end_date_str)
        if base_atr is None or np.isnan(base_atr):
            base_atr = base_price * 0.04 if base_price > 0 else 1.00

        # 2. 🚨【核心修正：消灭硬编码断层】使用对数连续函数自适应计算宏观ATR系数
        # 消除 5日到20日 之间的断层阶跃，实现物理维度的平滑过渡
        if df_period_days == 1:
            macro_atr_coef = 0.0
            # 极短周期微调细网格系数
            ratios = {"p_005": 0.05, "p_010": 0.12, "p_020": 0.25, "p_050": 0.40}
        else:
            # 天数越多，系数平滑递增，天生自带长周期防钝化锁死保护
            macro_atr_coef = round(0.3 + 0.35 * np.log2(df_period_days), 2)
            
            # 🚨【核心修正：防止大周期格子过粗】
            # 确保长周期（120、250日）下的最大格子步长不会因乘以大系数而变得无限大，维持筹码扫描的精度
            max_ratio = min(4.0, round(0.5 + 0.4 * np.log2(df_period_days), 2))
            ratios = {
                "p_005": round(0.05 + 0.09 * np.log2(df_period_days), 2),
                "p_010": round(0.10 + 0.17 * np.log2(df_period_days), 2),
                "p_020": round(0.20 + 0.29 * np.log2(df_period_days), 2),
                "p_050": round(0.40 + 0.45 * np.log2(df_period_days), 2)
            }

        # 执行筹码分布计算
        poc_matrix = {}
        # 🌟【最完美的正确位置】：在进入网格循环之前，将上一只股票的缓存彻底清空！
        _POC_CACHE.clear()  
        for key, atr_multiplier in ratios.items():
            if df_period_days == 1:
                true_poc_price, net_bias, net_bias_ratio = run_intraday_single_grid_atr_math_net_inflow(df_window, atr_multiplier, base_atr)
                poc_matrix[key] = true_poc_price
            else:
                true_poc_price, net_bias, net_bias_ratio = run_single_grid_calculation(df_window, target_dates_pool, atr_multiplier, base_atr, f"{df_period_days}日")
                poc_matrix[key] = true_poc_price

        p_005 = poc_matrix["p_005"]
        p_020 = poc_matrix["p_020"]

        # 3. 智能审计门限
        audit_threshold = (0.20 if df_period_days <= 5 else (0.40 if df_period_days <= 20 else 0.80)) * base_atr  
        
        raw_high = float(df_window["High"].max())
        raw_low = float(df_window["Low"].min())
        current_close = float(df_window["Close"].iloc[-1])
        is_audited = False

        if abs(p_005 - p_020) > audit_threshold:
            final_poc = p_020  
            is_audited = True
            audit_status = f"🚨 拦截异常！强制采信防噪网格({p_020:.2f}元)"
        else:
            final_poc = p_005  
            audit_status = f"🟢 筹码分布健康，多网格共振吻合"

        # 4. 🚨【核心修正：非对称全周期价格通道收拢】
        # 修正大跌或异常时等比例收缩导致的低吸支撑位虚高硬伤
        if macro_atr_coef > 0:
            if is_audited:
                # 审计异常时，上方阻力向下压紧（0.7），下方支撑允许保留弹性（0.9）防止左侧接飞刀
                macro_high = min(raw_high, final_poc + macro_atr_coef * base_atr * 0.7)
                macro_low = max(raw_low, final_poc - macro_atr_coef * base_atr * 0.9)
            else:
                if df_period_days >= 20:
                    # 针对大周期空头破位，执行不对称的向内收拢阀门
                    macro_high = min(raw_high, final_poc + macro_atr_coef * base_atr * 0.90)
                    macro_low = max(raw_low, final_poc - macro_atr_coef * base_atr * 0.98)
                else:
                    macro_high = min(raw_high, final_poc + macro_atr_coef * base_atr)
                    macro_low = max(raw_low, final_poc - macro_atr_coef * base_atr)
        else:
            macro_high = raw_high
            macro_low = raw_low

        # 5. 🚨【核心修正：正统几何对称五关价推演】
        # 放弃使用（High + Low + 2*POC）/ 4 这种破坏几何对称性的拼凑公式。
        # 恢复经典 CDP 的价格骨架，让支撑位（NL/AL）天生具备关于中轴的完整下延弹性，从根本上解决“支撑高于现价”的数学悖论。
        true_cdp = (macro_high + macro_low + current_close) / 3

        ah_poc = true_cdp + (macro_high - macro_low)                  
        nh_poc = 2 * true_cdp - macro_low                             
        nl_raw = 2 * true_cdp - macro_high
        al_raw = true_cdp - (macro_high - macro_low)       

        # 6. 安全阀门过滤（保留作为极限脏数据防御，但正常情况下由于经典公式的修复，此阀门极难被触发）
        if nl_raw >= current_close:
            nl_poc = current_close - (base_atr * 0.5)
        else:
            nl_poc = max(0.01, nl_raw)

        max_al_distance = nl_poc - (base_atr * 2.5)
        if al_raw <= max_al_distance:
            al_poc = nl_poc - (base_atr * 1.5)
        elif al_raw >= nl_poc:
            al_poc = nl_poc - (base_atr * 1.0)
        else:
            al_poc = max(0.01, al_raw)

        if nl_poc <= 0: nl_poc = 0.01
        if al_poc <= 0: al_poc = 0.01

        return {
            "final_poc": round(final_poc, 2),
            "net_bias": round(net_bias, 2),
            "net_bias_ratio": round(net_bias_ratio, 2),
            "true_cdp": round(true_cdp, 2),
            "al_poc": round(al_poc, 2),
            "nl_poc": round(nl_poc, 2),
            "nh_poc": round(nh_poc, 2),
            "ah_poc": round(ah_poc, 2),
            "audit_status": audit_status
        }
    except Exception as e:
        print(f" 🚨 核心总控引擎运行异常: {e}")
        return None
    
