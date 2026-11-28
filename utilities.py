"""This file contains other required functions for the model"""
import calendar

import pandas as pd

from Optimize import DT

MARKETS = (('m1', 'Market 1'), ('m2', 'Market 2'), ('m3', 'Market 3'))


def get_annual_summary(disp_df, stg_details):
    """Returns annual revenue, opex, energy, cycle, degradation and price statistics (metrics as rows, years as columns)."""
    df = disp_df.copy()
    df['timestamp'] = pd.to_datetime(df['timestamp'])
    has_windows = {'sim_window', 'stg_er', 'cycles'} <= set(df.columns)

    annual = {}
    for year, d in df.groupby(df['timestamp'].dt.year):
        days = d['timestamp'].dt.normalize().nunique()
        days_in_year = 366 if calendar.isleap(year) else 365

        revenue = {name: d[f'{m}_revenue'].sum() for m, name in MARKETS}
        total_revenue = sum(revenue.values())
        opex = stg_details['opex'] * days / days_in_year

        energy_charged = d['stg_ch'].sum() * DT
        energy_discharged = d['stg_dch'].sum() * DT
        buy_cost = sum((d[f'stg_ch_{m}'] * d[f'{m}_price']).sum() for m, _ in MARKETS) * DT
        sell_income = sum((d[f'stg_dch_{m}'] * d[f'{m}_price']).sum() for m, _ in MARKETS) * DT
        avg_buy = buy_cost / energy_charged if energy_charged else float('nan')
        avg_sell = sell_income / energy_discharged if energy_discharged else float('nan')

        stats = {'Days simulated': days}
        stats.update({f'Revenue - {name} (£)': value for name, value in revenue.items()})
        stats['Total revenue (£)'] = total_revenue
        stats['Opex (£)'] = opex
        stats['Net operating margin (£)'] = total_revenue - opex

        stats['Energy charged (MWh)'] = energy_charged
        stats['Energy discharged (MWh)'] = energy_discharged
        stats['Round-trip energy loss (MWh)'] = energy_charged - energy_discharged
        if has_windows:
            # rating at year end = last window's rating degraded by the cycles that window performed
            last_window = d[d['sim_window'] == d['sim_window'].max()]
            er_end = last_window['stg_er'].iloc[0] * (1 - stg_details['degr_rate']) ** last_window['cycles'].sum()
            stats['Cycles performed'] = d['cycles'].sum()
            stats['Energy rating at start of year (MWh)'] = d['stg_er'].iloc[0]
            stats['Energy rating at end of year (MWh)'] = er_end

        stats.update({f'Average price - {name} (£/MWh)': d[f'{m}_price'].mean() for m, name in MARKETS})

        annual[year] = stats

    return pd.DataFrame(annual)


def get_project_summary(stg_details, annual_df):
    """Returns project inputs (incl. capex/opex) and simple feasibility indicators over the simulated years."""
    avg_revenue = annual_df.loc['Total revenue (£)'].mean()
    avg_margin = annual_df.loc['Net operating margin (£)'].mean()
    payback = stg_details['capex'] / avg_margin if avg_margin > 0 else None

    rows = [
        ('Charge power rating (MW)', stg_details['ch_pr']),
        ('Discharge power rating (MW)', stg_details['dch_pr']),
        ('Energy rating at start (MWh)', stg_details['er']),
        ('Charge efficiency', stg_details['ch_eff']),
        ('Discharge efficiency', stg_details['dch_eff']),
        ('Degradation per cycle (fraction of rating)', stg_details['degr_rate']),
        ('Design life (years)', stg_details['life_yrs']),
        ('Design life (cycles)', stg_details['life_cyc']),
        ('Cycle budget per year', stg_details['life_cyc'] / stg_details['life_yrs']),
        ('Capex (£)', stg_details['capex']),
        ('Opex (£/year)', stg_details['opex']),
        ('Years simulated', f"{annual_df.columns.min()}-{annual_df.columns.max()}"),
        ('Average annual revenue (£)', avg_revenue),
        ('Average annual net operating margin (£)', avg_margin),
        ('Simple payback (years), undiscounted', payback),
    ]
    return pd.DataFrame(rows, columns=['Item', 'Value'])
