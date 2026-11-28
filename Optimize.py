""" This is the core i.e. optimization engine of this python project"""

import numpy as np
import pandas as pd
from highspy import *


# stg_degr_rate = 0.0001 /cycle
# stg_life_time = 10 Yrs or 5000 Cycles

DT = 0.5  # hours per settlement period (half-hourly data)

DEGR_COST = 0.001     # £/MWh discharged, small wear penalty in the objective (not included in reported revenue)
MIP_REL_GAP = 0.01  # stop once the solution is proven within 1% of optimal

IIS_BOUND = {2: 'lower', 3: 'upper', 4: 'lower & upper'}


def _append_log(log_file, text):
    """Appends a line of text to the solver log file, if one is in use."""
    if log_file:
        with open(log_file, 'a', encoding='utf-8') as f:
            f.write(text + '\n')


def _group_iis(entries):
    """Collapses IIS entries of the same array (e.g. stg_dch0..stg_dch143) into one line each."""
    groups = {}
    for kind, name, bound in entries:
        base = name.rstrip('0123456789')
        index = name[len(base):]
        groups.setdefault((kind, base, IIS_BOUND.get(int(bound), bound)), []).append(index)
    lines = []
    for (kind, base, bound), indices in groups.items():
        numbered = sorted(int(i) for i in indices if i)
        if numbered:
            where = f"[{numbered[0]}]" if len(numbered) == 1 else f"[{numbered[0]}..{numbered[-1]}] x {len(numbered)}"
        else:
            where = ""
        lines.append(f"  {kind:<10} {base}{where} ({bound} bound)")
    return lines


def _check_solution(h, label, log_file):
    """Raises with the IIS if the model is infeasible, or if the solver found no feasible solution."""
    status = h.getModelStatus()
    if status == HighsModelStatus.kOptimal:
        return

    if status == HighsModelStatus.kInfeasible:
        iis_status, iis = h.getIis()
        lines = [f"{label}: model is infeasible."]
        if iis_status == HighsStatus.kOk and (len(iis.row_index_) or len(iis.col_index_)):
            lines.append("Irreducible infeasible set (IIS), the conflicting constraints and bounds:")
            entries = [('constraint', h.getRowName(i)[1], b) for i, b in zip(iis.row_index_, iis.row_bound_)]
            entries += [('variable', h.getColName(j)[1], b) for j, b in zip(iis.col_index_, iis.col_bound_)]
            lines += _group_iis(entries)
        else:
            lines.append("No IIS found (the LP relaxation may be feasible; the conflict involves integrality).")
        message = "\n".join(lines)
        _append_log(log_file, message)
        raise RuntimeError(message)

    if int(h.getInfo().primal_solution_status) != 2:  # 2 = feasible solution available
        message = f"{label}: solver stopped ({h.modelStatusToString(status)}) without a feasible solution."
        _append_log(log_file, message)
        raise RuntimeError(message)

    print(f"Warning, {label}: solver stopped ({h.modelStatusToString(status)}); using best solution found, "
          f"gap {h.getInfo().mip_gap:.2%}.")


def get_optimal_schedule(stg_details, cycle_limit, hh_price_df, daily_price_df, log_file=None):
    """Solves the BESS dispatch MIP over the given price window and returns the solved dispatch DataFrame."""

    n_periods = len(hh_price_df)
    label = f"Window {hh_price_df.iloc[0, 0]:%Y-%m-%d} to {hh_price_df.iloc[-1, 0]:%Y-%m-%d}"

    m1_price = hh_price_df.iloc[:, 1].to_numpy()      # £/MWh, Market 1 price, half-hourly
    m2_price = hh_price_df.iloc[:, 2].to_numpy()      # £/MWh, Market 2 price, half-hourly
    m3_price = daily_price_df.iloc[:, 1].to_numpy()   # £/MWh, Market 3 price, daily

    ch_pr = stg_details['ch_pr']        # MW, charge power rating
    dch_pr = stg_details['dch_pr']      # MW, discharge power rating
    stg_er = stg_details['er']          # MWh, energy rating
    ch_eff = stg_details['ch_eff']
    dch_eff = stg_details['dch_eff']
    life_yrs = stg_details['life_yrs']
    life_cyc = stg_details['life_cyc']
    degr_rate = stg_details['degr_rate']
    capex = stg_details['capex']
    opex = stg_details['opex']
    soc_high = 1.0  # Lower limit for the SoC as fraction of Storage volume
    soc_low = 0.0   # Higher limit for the SoC as fraction of Storage volume
    init_soc = soc_low * stg_er  # MWh, state of charge at the start of the window



    h = Highs()
    h.setOptionValue('mip_rel_gap', MIP_REL_GAP)
    # output_flag=False would also silence the log file, so only the console output is switched off
    h.setOptionValue('log_to_console', False)
    if log_file:
        _append_log(log_file, f"\n===== {label} =====")
        h.setOptionValue('log_file', log_file)
    else:
        h.setOptionValue('output_flag', False)

    n_days = len(daily_price_df)

    stg_ch = h.addVariables(n_periods, lb=0, ub=ch_pr, name_prefix='stg_ch')     # BESS charging, MW
    stg_dch = h.addVariables(n_periods, lb=0, ub=dch_pr, name_prefix='stg_dch')  # BESS discharging, MW
    soc = h.addVariables(n_periods, lb=soc_low * stg_er, ub=soc_high * stg_er, name_prefix='soc')          # BESS state of charge, MWh

    stg_ch_m1 = h.addVariables(n_periods, lb=0, ub=ch_pr, name_prefix='stg_ch_m1')     # BESS charging from Market 1, MW
    stg_ch_m2 = h.addVariables(n_periods, lb=0, ub=ch_pr, name_prefix='stg_ch_m2')     # BESS charging from Market 2, MW
    stg_ch_m3 = h.addVariables(n_days, lb=0, ub=ch_pr, name_prefix='stg_ch_m3')        # BESS charging from Market 3, MW

    stg_dch_m1 = h.addVariables(n_periods, lb=0, ub=dch_pr, name_prefix='stg_dch_m1')  # BESS discharging to Market 1, MW
    stg_dch_m2 = h.addVariables(n_periods, lb=0, ub=dch_pr, name_prefix='stg_dch_m2')  # BESS discharging to Market 2, MW
    stg_dch_m3 = h.addVariables(n_days, lb=0, ub=dch_pr, name_prefix='stg_dch_m3')     # BESS discharging to Market 3, MW

    periods_per_day = n_periods // n_days  # half-hourly periods per daily period
    stg_ch_m3_hh = np.repeat(stg_ch_m3, periods_per_day)    # Market 3 charging, expanded to half-hourly
    stg_dch_m3_hh = np.repeat(stg_dch_m3, periods_per_day)  # Market 3 discharging, expanded to half-hourly

    # total charging/discharging = sum across the three markets, at every half-hourly interval
    h.addConstrs(stg_ch == stg_ch_m1 + stg_ch_m2 + stg_ch_m3_hh, name_prefix='stg_ch_balance_')
    h.addConstrs(stg_dch == stg_dch_m1 + stg_dch_m2 + stg_dch_m3_hh, name_prefix='stg_dch_balance_')

    # no simultaneous charging and discharging in the same half-hour period
    is_charging = h.addVariables(n_periods, lb=0, ub=1, type=HighsVarType.kInteger, name_prefix='is_charging')
    h.addConstrs(stg_ch <= ch_pr * is_charging, name_prefix='ch_exclusive_')
    h.addConstrs(stg_dch <= dch_pr * (1 - is_charging), name_prefix='dch_exclusive_')

    # SoC balance: soc_t = soc_(t-1) + ch_eff * charge_t * DT - discharge_t * DT / dch_eff
    h.addConstr(soc[0] == init_soc + ch_eff * stg_ch[0] * DT - stg_dch[0] * DT / dch_eff, name='soc_balance_init')
    h.addConstrs(soc[1:] == soc[:-1] + ch_eff * stg_ch[1:] * DT - stg_dch[1:] * DT / dch_eff, name_prefix='soc_balance_')

    # end the window with the same SoC it started with
    h.addConstr(soc[n_periods - 1] == init_soc, name='soc_balance_end')

    # cycle limit: energy discharged out of storage / energy rating <= cycle_limit
    cycles = (stg_dch.sum() * DT / dch_eff) / stg_er
    h.addConstr(cycles <= cycle_limit, name='cycle_limit')

    # revenue = (discharge - charge) * price, summed across all periods and all three markets
    revenue = (((stg_dch_m1 - stg_ch_m1) * m1_price).sum()
               + ((stg_dch_m2 - stg_ch_m2) * m2_price).sum()) * DT \
              + ((stg_dch_m3 - stg_ch_m3) * m3_price).sum() * 24  # hours per day

    # small wear cost per MWh discharged discourages low-value cycling
    degradation_cost = stg_dch.sum() * DT * DEGR_COST

    h.setMaximize()
    h.setObjective(revenue - degradation_cost)

    h.run()
    _check_solution(h, label, log_file)

    m3_price_hh = np.repeat(m3_price, periods_per_day)  # Market 3 price, expanded to half-hourly

    stg_ch_m1_val = h.val(stg_ch_m1)
    stg_ch_m2_val = h.val(stg_ch_m2)
    stg_ch_m3_val = h.val(stg_ch_m3_hh)
    stg_dch_m1_val = h.val(stg_dch_m1)
    stg_dch_m2_val = h.val(stg_dch_m2)
    stg_dch_m3_val = h.val(stg_dch_m3_hh)

    disp_df = pd.DataFrame({
        # array inputs
        'timestamp': hh_price_df.iloc[:, 0].to_numpy(),
        'm1_price': m1_price,
        'm2_price': m2_price,
        'm3_price': m3_price_hh,

        # decision variables
        'stg_ch': h.val(stg_ch),
        'stg_dch': h.val(stg_dch),
        'soc': h.val(soc),
        'stg_ch_m1': stg_ch_m1_val,
        'stg_ch_m2': stg_ch_m2_val,
        'stg_ch_m3': stg_ch_m3_val,
        'stg_dch_m1': stg_dch_m1_val,
        'stg_dch_m2': stg_dch_m2_val,
        'stg_dch_m3': stg_dch_m3_val,
        'is_charging': h.val(is_charging),

        # marketwise instantaneous revenue
        'm1_revenue': (stg_dch_m1_val - stg_ch_m1_val) * m1_price * DT,
        'm2_revenue': (stg_dch_m2_val - stg_ch_m2_val) * m2_price * DT,
        'm3_revenue': (stg_dch_m3_val - stg_ch_m3_val) * m3_price_hh * DT,
    }, index=range(n_periods))

    return disp_df


if __name__ == "__main__":
    print("in main")

