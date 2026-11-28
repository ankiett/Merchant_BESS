"""This file contains all the functions required for Excel/csv related processing"""
import pandas as pd
import openpyxl as xl


def read_inputs(path="Inputs.xlsx"):
    """Reads BESS parameters and half-hourly/daily market prices from the input workbook."""

    hh_price_df = pd.read_excel(path, sheet_name='Half-hourly data').iloc[:, :3]
    daily_price_df = pd.read_excel(path, sheet_name='Daily data')

    wb = xl.load_workbook(path, data_only=True)

    stg_details = {
        'ch_pr': wb["Data"]["B2"].value,
        'dch_pr': wb["Data"]["B3"].value,
        'er': wb["Data"]["B4"].value,
        'ch_eff': 1 - wb["Data"]["B5"].value,  # Loss to eff
        'dch_eff': 1 - wb["Data"]["B6"].value,  # Loss to eff
        'life_yrs': wb["Data"]["B7"].value,
        'life_cyc': wb["Data"]["B8"].value,
        'degr_rate': wb["Data"]["B9"].value/100,  # converted to unit value
        'capex': wb["Data"]["B10"].value,
        'opex': wb["Data"]["B11"].value,  # per year cost
    }

    input_dict = {
        "stg_details": stg_details,
        "hh_price_df": hh_price_df,
        "daily_price_df": daily_price_df,
    }

    return input_dict


# internal disp_df column -> heading shown in the Excel output
DISPATCH_HEADINGS = {
    'timestamp': 'Time',
    'm1_price': 'M1 price (£/MWh)',
    'm2_price': 'M2 price (£/MWh)',
    'm3_price': 'M3 price (£/MWh)',
    'stg_ch': 'Charge (MW)',
    'stg_dch': 'Discharge (MW)',
    'soc': 'SoC (MWh)',
    'stg_ch_m1': 'M1 charge (MW)',
    'stg_ch_m2': 'M2 charge (MW)',
    'stg_ch_m3': 'M3 charge (MW)',
    'stg_dch_m1': 'M1 discharge (MW)',
    'stg_dch_m2': 'M2 discharge (MW)',
    'stg_dch_m3': 'M3 discharge (MW)',
    'is_charging': 'Charging (1/0)',
    'm1_revenue': 'M1 revenue (£)',
    'm2_revenue': 'M2 revenue (£)',
    'm3_revenue': 'M3 revenue (£)',
    'sim_window': 'Sim window',
    'stg_er': 'Energy rating (MWh)',
    'cycles': 'Cycles',
}


def read_dispatch(path):
    """Reads a dispatch table written by write_outputs (or a plain CSV) back with internal column names."""
    if path.lower().endswith('.csv'):
        df = pd.read_csv(path)
    else:
        sheets = pd.ExcelFile(path).sheet_names
        df = pd.read_excel(path, sheet_name='Dispatch' if 'Dispatch' in sheets else 0)
    return df.rename(columns={v: k for k, v in DISPATCH_HEADINGS.items()})


def _number_format(label):
    """Picks an Excel number format from a metric label's unit."""
    label = str(label)
    if '(£/MWh)' in label:
        return '#,##0.00'
    if '(£' in label:
        return '#,##0'
    if 'Energy rating' in label:
        return '0.0000'
    if '(MWh)' in label or 'Cycle' in label:
        return '#,##0.0'
    if 'payback' in label:
        return '0.0'
    if 'efficiency' in label or 'Degradation' in label:
        return '0.00000'
    return 'General'


def write_outputs(path, disp_df, annual_df, project_df):
    """Writes the annual summary, project inputs/feasibility and full dispatch to one Excel workbook."""
    with pd.ExcelWriter(path, engine='openpyxl') as xw:
        annual_df.to_excel(xw, sheet_name='Annual Summary', index_label='Metric')
        project_df.to_excel(xw, sheet_name='Project', index=False)
        disp_df.rename(columns=DISPATCH_HEADINGS).to_excel(xw, sheet_name='Dispatch', index=False)

        ws = xw.book['Annual Summary']
        ws.column_dimensions['A'].width = 44
        for col in range(2, ws.max_column + 1):
            ws.column_dimensions[xl.utils.get_column_letter(col)].width = 14
        for row in ws.iter_rows(min_row=2):
            for cell in row[1:]:
                cell.number_format = _number_format(row[0].value)
        ws.freeze_panes = 'B2'

        ws = xw.book['Project']
        ws.column_dimensions['A'].width = 44
        ws.column_dimensions['B'].width = 18
        for label, value in ws.iter_rows(min_row=2):
            value.number_format = _number_format(label.value)

        ws = xw.book['Dispatch']
        for col in range(1, ws.max_column + 1):
            ws.column_dimensions[xl.utils.get_column_letter(col)].width = 18 if col == 1 else 13
            ws.cell(row=1, column=col).alignment = xl.styles.Alignment(wrap_text=True, vertical='top')
        ws.row_dimensions[1].height = 30
        ws.freeze_panes = 'B2'

