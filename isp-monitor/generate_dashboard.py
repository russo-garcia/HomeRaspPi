import pandas as pd
import glob
import os
from datetime import datetime, timedelta

# --- CONFIGURATION ---
LOG_DIR = "/home/russogarcia/isp-monitor/logs"
OUTPUT_FILE = "/home/russogarcia/isp-monitor/index.html"

def get_file_stats(filepath, just_counts=False):
    """Reads a CSV. If just_counts=True, we skip parsing dates to save RAM."""
    try:
        if just_counts:
            # OPTIMIZATION: Only read the Status column for older files
            df = pd.read_csv(filepath, usecols=[2], names=["Status"], header=0, on_bad_lines='skip')
            connected = (df['Status'] == 'connected').sum()
            total = len(df)
            return None, connected, total
        else:
            # For today, we need dates for the graph
            df = pd.read_csv(filepath, names=["Date", "Time", "Status"], header=0, on_bad_lines='skip')
            df['Datetime'] = pd.to_datetime(df['Date'] + ' ' + df['Time'])
            df['State'] = df['Status'].apply(lambda x: 1 if x == 'connected' else 0)
            return df, df['State'].sum(), len(df)
    except:
        return None, 0, 0

def generate_html():
    files = glob.glob(os.path.join(LOG_DIR, "*.csv"))
    if not files: return

    files.sort(key=os.path.getmtime, reverse=True)
    
    # --- BUCKET 1: Last 24 Hours ---
    df_24h_list = []
    
    # Load Today
    df_today, _, _ = get_file_stats(files[0], just_counts=False)
    if df_today is not None: df_24h_list.append(df_today)

    # Load Yesterday if today is sparse
    if len(files) > 1 and len(df_today) < 86400:
        df_yesterday, _, _ = get_file_stats(files[1], just_counts=False)
        if df_yesterday is not None: df_24h_list.append(df_yesterday)
    
    if df_24h_list:
        full_24h_df = pd.concat(df_24h_list)
        now = datetime.now()
        strict_24h = full_24h_df[full_24h_df['Datetime'] > (now - timedelta(hours=24))]
        
        up_24h = strict_24h['State'].sum()
        total_24h = len(strict_24h)
        score_24h = (up_24h / total_24h * 100) if total_24h > 0 else 0
        
        # Graph Data (Resampled)
        chart_df = strict_24h.sort_values('Datetime')
        if len(chart_df) > 1000: chart_df = chart_df.iloc[::60, :]
        
        labels = chart_df['Datetime'].dt.strftime('%H:%M').tolist()
        data_points = chart_df['State'].tolist()
    else:
        score_24h, total_24h = 0, 0
        labels, data_points = [], []

    # --- BUCKET 2 & 3: 7 Days and 30 Days ---
    # 7 Days
    files_7d = files[:7]
    up_7d, total_7d = 0, 0
    for f in files_7d:
        _, u, t = get_file_stats(f, just_counts=True)
        up_7d += u
        total_7d += t
    score_7d = (up_7d / total_7d * 100) if total_7d > 0 else 0

    # 30 Days
    files_30d = files[:31]
    up_30d, total_30d = 0, 0
    for f in files_30d:
        _, u, t = get_file_stats(f, just_counts=True)
        up_30d += u
        total_30d += t
    score_30d = (up_30d / total_30d * 100) if total_30d > 0 else 0

    # --- HTML GENERATION (With Encoding Fixes) ---
    html_content = f"""
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8"> <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>ISP Monitor</title>
        <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
        <style>
            body {{ font-family: 'Segoe UI', sans-serif; padding: 20px; background: #f4f6f9; color: #333; }}
            .stats-container {{ display: flex; gap: 15px; justify-content: center; flex-wrap: wrap; margin-bottom: 20px; }}
            .card {{ background: white; padding: 15px; border-radius: 12px; box-shadow: 0 4px 6px rgba(0,0,0,0.05); flex: 1; min-width: 200px; text-align: center; }}
            .metric {{ font-size: 2em; font-weight: bold; color: #27ae60; margin: 10px 0; }}
            .metric.bad {{ color: #c0392b; }}
            .metric.warn {{ color: #f39c12; }}
            .label {{ font-size: 0.9em; color: #7f8c8d; text-transform: uppercase; letter-spacing: 1px; }}
            .sub {{ font-size: 0.8em; color: #95a5a6; }}
            .graph-card {{ background: white; padding: 20px; border-radius: 12px; box-shadow: 0 4px 6px rgba(0,0,0,0.05); }}
            a {{ text-decoration: none; color: #2980b9; font-weight: bold; }}
        </style>
        <meta http-equiv="refresh" content="60">
    </head>
    <body>
        <h2 style="text-align:center;">📡 Network Status</h2>
        
        <div class="stats-container">
            <div class="card">
                <div class="label">Last 24 Hours</div>
                <div class="metric {'bad' if score_24h < 95 else ('warn' if score_24h < 99 else '')}">{score_24h:.2f}%</div>
                <div class="sub">{total_24h:,} checks</div>
            </div>
            <div class="card">
                <div class="label">7 Days</div>
                <div class="metric {'bad' if score_7d < 95 else ('warn' if score_7d < 99 else '')}">{score_7d:.2f}%</div>
                <div class="sub">{total_7d:,} checks</div>
            </div>
            <div class="card">
                <div class="label">30 Days</div>
                <div class="metric {'bad' if score_30d < 95 else ('warn' if score_30d < 99 else '')}">{score_30d:.2f}%</div>
                <div class="sub">{total_30d:,} checks</div>
            </div>
        </div>

        <div class="graph-card">
            <canvas id="uptimeChart" style="max-height: 300px;"></canvas>
        </div>
        
        <p style="text-align:center; margin-top:20px;"><a href="logs/">📂 Download Daily Logs</a></p>

        <script>
            new Chart(document.getElementById('uptimeChart'), {{
                type: 'line',
                data: {{
                    labels: {labels},
                    datasets: [{{
                        label: 'Connection Status',
                        data: {data_points},
                        borderColor: '#2980b9',
                        backgroundColor: 'rgba(41, 128, 185, 0.1)',
                        borderWidth: 1,
                        stepped: true,
                        fill: true,
                        pointRadius: 0
                    }}]
                }},
                options: {{
                    responsive: true,
                    maintainAspectRatio: false,
                    scales: {{ y: {{ display: false, min: 0, max: 1.1 }}, x: {{ ticks: {{ maxTicksLimit: 12 }} }} }},
                    plugins: {{ legend: {{ display: false }} }}
                }}
            }});
        </script>
    </body>
    </html>
    """
    
    # ENCODING FIX: Explicitly write as UTF-8
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        f.write(html_content)

if __name__ == "__main__":
    generate_html()
