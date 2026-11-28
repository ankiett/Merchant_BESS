"""This is the entrypoint of the project"""
import time

import pandas as pd

from excel_processing import read_inputs, write_outputs
from Optimize import get_optimal_schedule, DT
from utilities import get_annual_summary, get_project_summary
from visualize import build_dashboard


if __name__ == "__main__":
    print("in main")

    input = read_inputs()

    no_of_months_to_simulate = 6  # divides 12, so windows never straddle a year

    hh_price_df = input["hh_price_df"]
    daily_price_df = input["daily_price_df"]

    hh_dates = hh_price_df.iloc[:, 0].dt.normalize()
    daily_dates = daily_price_df.iloc[:, 0]

    first_month = daily_dates.min().to_period('M').to_timestamp()
    window_starts = pd.date_range(first_month, daily_dates.max(), freq=f'{no_of_months_to_simulate}MS')
    no_of_simulation_windows = len(window_starts)

    yearly_disp_dfs = {}

    stg_details = input["stg_details"]
    initial_stg_details = dict(stg_details)  # 'er' in stg_details is degraded window by window below

    cycles_per_day = stg_details["life_cyc"]/(stg_details["life_yrs"] * 365)

    log_file = "highs.log"
    open(log_file, "w").close()  # HiGHS appends, so start each run with an empty log

    sim_start = time.perf_counter()

    for window, window_start_date in enumerate(window_starts):
        window_start = time.perf_counter()
        window_end_date = window_start_date + pd.DateOffset(months=no_of_months_to_simulate)

        sliced_hh_price_df = hh_price_df[(hh_dates >= window_start_date) & (hh_dates < window_end_date)]
        sliced_daily_price_df = daily_price_df[(daily_dates >= window_start_date) & (daily_dates < window_end_date)]

        cycle_limit = len(sliced_daily_price_df) * cycles_per_day

        disp_df = get_optimal_schedule(stg_details, cycle_limit, sliced_hh_price_df, sliced_daily_price_df,
                                       log_file=log_file)

        # cycles performed = energy discharged out of storage / energy rating (same definition as the constraint)
        disp_df['sim_window'] = window
        disp_df['stg_er'] = stg_details['er']
        disp_df['cycles'] = disp_df['stg_dch'] * DT / stg_details['dch_eff'] / stg_details['er']
        yearly_disp_dfs.setdefault(window_start_date.year, []).append(disp_df)

        cycles = disp_df['cycles'].sum()

        # degrade energy rating for the next window
        stg_details['er'] = stg_details['er'] * (1 - stg_details['degr_rate']) ** cycles

        print(f"Window {window + 1}/{no_of_simulation_windows} "
              f"({window_start_date:%Y-%m-%d} to {window_end_date - pd.Timedelta(days=1):%Y-%m-%d}): "
              f"{time.perf_counter() - window_start:.1f} s")

    print(f"Total simulation time: {time.perf_counter() - sim_start:.1f} s")

    clubbed_disp_df = pd.concat([df for dfs in yearly_disp_dfs.values() for df in dfs], ignore_index=True)
    annual_df = get_annual_summary(clubbed_disp_df, initial_stg_details)
    project_df = get_project_summary(initial_stg_details, annual_df)
    print(annual_df.round(2).to_string())

    write_outputs("Output.xlsx", clubbed_disp_df, annual_df, project_df)
    build_dashboard(clubbed_disp_df, "dispatch_dashboard.html")
    print("Saved Output.xlsx and dispatch_dashboard.html")





