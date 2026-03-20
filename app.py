"""
COG Analysis – Flask Application
Supply-chain Center of Gravity network optimization tool.
"""

import os
import io
import json
import uuid
from datetime import datetime

import pandas as pd
from flask import (Flask, render_template, request, jsonify,
                   send_file, session)
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

from optimizer import run_cog_optimization

app = Flask(__name__)
app.secret_key = os.urandom(24)

UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), 'uploads')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# In-memory store keyed by session
_data_store: dict = {}


def _sid():
    if 'sid' not in session:
        session['sid'] = str(uuid.uuid4())
    return session['sid']


def _store(key=None, value=None):
    sid = _sid()
    if sid not in _data_store:
        _data_store[sid] = {}
    if key is None:
        return _data_store[sid]
    if value is not None:
        _data_store[sid][key] = value
    return _data_store[sid].get(key)


# ── Routes ───────────────────────────────────────────────────────────────

@app.route('/')
def index():
    return render_template('index.html')


@app.route('/api/upload', methods=['POST'])
def upload():
    """Parse an uploaded XLSX file into locations + flows."""
    if 'file' not in request.files:
        return jsonify(error='No file uploaded'), 400

    f = request.files['file']
    if not f.filename.endswith(('.xlsx', '.xls')):
        return jsonify(error='Please upload an Excel (.xlsx) file'), 400

    try:
        xls = pd.ExcelFile(f, engine='openpyxl')
    except Exception as e:
        return jsonify(error=f'Cannot read Excel file: {e}'), 400

    # --- Parse Locations sheet ---
    loc_sheet = None
    for name in xls.sheet_names:
        if name.lower() in ('locations', 'nodes', 'sites'):
            loc_sheet = name
            break
    if loc_sheet is None:
        loc_sheet = xls.sheet_names[0]

    df_loc = pd.read_excel(xls, sheet_name=loc_sheet)
    df_loc.columns = [c.strip().lower().replace(' ', '_') for c in df_loc.columns]

    required_loc = {'latitude', 'longitude', 'type'}
    if not required_loc.issubset(set(df_loc.columns)):
        return jsonify(
            error=f'Locations sheet must have columns: {required_loc}. '
                  f'Found: {list(df_loc.columns)}'
        ), 400

    if 'id' not in df_loc.columns and 'location_id' not in df_loc.columns:
        df_loc['id'] = [f'LOC_{i+1}' for i in range(len(df_loc))]
    elif 'location_id' in df_loc.columns:
        df_loc.rename(columns={'location_id': 'id'}, inplace=True)
    df_loc['id'] = df_loc['id'].astype(str)

    if 'name' not in df_loc.columns:
        df_loc['name'] = df_loc['id']
    df_loc['name'] = df_loc['name'].astype(str)

    locations = df_loc.to_dict('records')
    for loc in locations:
        loc['latitude'] = float(loc['latitude'])
        loc['longitude'] = float(loc['longitude'])

    # --- Parse Flows sheet ---
    flow_sheet = None
    for name in xls.sheet_names:
        if name.lower() in ('flows', 'shipments', 'transportation'):
            flow_sheet = name
            break

    flows = []
    if flow_sheet:
        df_flow = pd.read_excel(xls, sheet_name=flow_sheet)
        df_flow.columns = [c.strip().lower().replace(' ', '_') for c in df_flow.columns]

        required_flow = {'origin_id', 'destination_id', 'volume'}
        if not required_flow.issubset(set(df_flow.columns)):
            return jsonify(
                error=f'Flows sheet must have columns: {required_flow}. '
                      f'Found: {list(df_flow.columns)}'
            ), 400

        df_flow['origin_id'] = df_flow['origin_id'].astype(str)
        df_flow['destination_id'] = df_flow['destination_id'].astype(str)
        if 'product' not in df_flow.columns:
            df_flow['product'] = 'General'
        flows = df_flow.to_dict('records')

    _store('locations', locations)
    _store('flows', flows)
    _store('optimization_result', None)

    return jsonify(
        locations=locations,
        flows=flows,
        message=f'Loaded {len(locations)} locations and {len(flows)} flows.'
    )


@app.route('/api/optimize', methods=['POST'])
def optimize():
    """Run the COG optimization."""
    locations = _store('locations')
    flows = _store('flows')

    if not locations:
        return jsonify(error='No data loaded. Please upload a file first.'), 400

    body = request.get_json(silent=True) or {}
    num_cogs = int(body.get('num_cogs', 3))

    if num_cogs < 1:
        return jsonify(error='Number of COG sites must be at least 1.'), 400

    try:
        result = run_cog_optimization(locations, flows, num_cogs)
    except Exception as e:
        return jsonify(error=str(e)), 500

    _store('optimization_result', result)
    return jsonify(result)


def _styled_workbook():
    """Return shared styling helpers for Excel exports."""
    wb = Workbook()
    header_font = Font(bold=True, color='FFFFFF', size=11)
    header_fill = PatternFill('solid', fgColor='2C3E50')
    header_align = Alignment(horizontal='center', vertical='center')
    thin_border = Border(
        left=Side(style='thin'), right=Side(style='thin'),
        top=Side(style='thin'), bottom=Side(style='thin'),
    )

    def style_header(ws):
        for cell in ws[1]:
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_align
            cell.border = thin_border

    return wb, style_header


def _add_locations_sheet(wb, locations, style_header, title='Locations'):
    """Write Locations data into a worksheet."""
    ws = wb.active
    ws.title = title
    ws.append(['ID', 'Name', 'Type', 'Latitude', 'Longitude'])
    for loc in locations:
        ws.append([loc['id'], loc['name'], loc['type'],
                   loc['latitude'], loc['longitude']])
    style_header(ws)
    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width = 22
    return ws


def _add_flows_sheet(wb, flows, style_header, title='Flows'):
    """Write Flows data into a worksheet."""
    ws = wb.create_sheet(title)
    ws.append(['Origin ID', 'Destination ID', 'Volume', 'Product'])
    for f in flows:
        ws.append([f['origin_id'], f['destination_id'],
                   f['volume'], f.get('product', '')])
    style_header(ws)
    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width = 18
    return ws


def _send_workbook(wb, filename):
    """Serialize a workbook and return as a Flask file download."""
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return send_file(buf, as_attachment=True,
                     download_name=filename,
                     mimetype='application/vnd.openxmlformats-'
                              'officedocument.spreadsheetml.sheet')


@app.route('/api/export-input', methods=['GET'])
def export_input():
    """Download the currently loaded input data (Locations + Flows) as XLSX."""
    locations = _store('locations') or []
    flows = _store('flows') or []

    if not locations:
        return jsonify(error='No data loaded yet.'), 400

    wb, style_header = _styled_workbook()
    _add_locations_sheet(wb, locations, style_header)
    _add_flows_sheet(wb, flows, style_header)

    ts = datetime.now().strftime('%Y%m%d_%H%M%S')
    return _send_workbook(wb, f'COG_Input_Data_{ts}.xlsx')


@app.route('/api/export', methods=['GET'])
def export():
    """Export optimization output (COG sites, optimized flows, summary) plus
    the original input data into a single XLSX workbook."""
    locations = _store('locations') or []
    flows = _store('flows') or []
    result = _store('optimization_result')

    if not result:
        return jsonify(error='No optimization results yet. '
                             'Run the optimizer first.'), 400

    wb, style_header = _styled_workbook()

    # -- Input sheets for reference --
    _add_locations_sheet(wb, locations, style_header, 'Input - Locations')
    _add_flows_sheet(wb, flows, style_header, 'Input - Flows')

    # -- COG Sites sheet --
    ws_cog = wb.create_sheet('COG Sites')
    ws_cog.append(['ID', 'Name', 'Latitude', 'Longitude',
                   'Total Volume', 'Assigned Locations'])
    for c in result['cog_sites']:
        ws_cog.append([
            c['id'], c['name'], c['latitude'], c['longitude'],
            c['total_volume'], ', '.join(c['assigned_locations']),
        ])
    style_header(ws_cog)
    for col in ws_cog.columns:
        ws_cog.column_dimensions[col[0].column_letter].width = 22

    # -- Optimized Flows sheet --
    ws_opt = wb.create_sheet('Optimized Flows')
    ws_opt.append(['Origin ID', 'Destination ID', 'Volume',
                   'Product', 'Flow Type'])
    for f in result['optimized_flows']:
        ws_opt.append([f['origin_id'], f['destination_id'],
                       f['volume'], f.get('product', ''),
                       f.get('flow_type', '')])
    style_header(ws_opt)
    for col in ws_opt.columns:
        ws_opt.column_dimensions[col[0].column_letter].width = 18

    # -- Summary sheet --
    ws_sum = wb.create_sheet('Summary')
    ws_sum.append(['Metric', 'Value'])
    for k, v in result['summary'].items():
        label = k.replace('_', ' ').title()
        ws_sum.append([label, v])
    style_header(ws_sum)
    ws_sum.column_dimensions['A'].width = 35
    ws_sum.column_dimensions['B'].width = 20

    ts = datetime.now().strftime('%Y%m%d_%H%M%S')
    return _send_workbook(wb, f'COG_Output_Results_{ts}.xlsx')


@app.route('/api/template', methods=['GET'])
def download_template():
    """Download a blank XLSX template with sample data."""
    wb = Workbook()
    header_font = Font(bold=True, color='FFFFFF', size=11)
    header_fill = PatternFill('solid', fgColor='1A73E8')
    note_font = Font(italic=True, color='666666', size=10)
    thin_border = Border(
        left=Side(style='thin'), right=Side(style='thin'),
        top=Side(style='thin'), bottom=Side(style='thin'),
    )

    def style_header(ws):
        for cell in ws[1]:
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal='center', vertical='center')
            cell.border = thin_border

    # -- Locations sheet with sample data --
    ws = wb.active
    ws.title = 'Locations'
    ws.append(['id', 'name', 'type', 'latitude', 'longitude'])

    sample_locations = [
        ['S1', 'Monterrey Plant', 'Supplier', 25.6866, -100.3161],
        ['S2', 'Guadalajara Plant', 'Supplier', 20.6597, -103.3496],
        ['S3', 'Puebla Factory', 'Supplier', 19.0414, -98.2063],
        ['C1', 'Mexico City', 'Customer', 19.4326, -99.1332],
        ['C2', 'Cancun', 'Customer', 21.1619, -86.8515],
        ['C3', 'Merida', 'Customer', 20.9674, -89.5926],
        ['C4', 'Leon', 'Customer', 21.1221, -101.6860],
        ['C5', 'Tijuana', 'Customer', 32.5149, -117.0382],
        ['C6', 'Queretaro', 'Customer', 20.5888, -100.3899],
        ['C7', 'Oaxaca', 'Customer', 17.0732, -96.7266],
        ['C8', 'Villahermosa', 'Customer', 17.9893, -92.9475],
        ['C9', 'Veracruz', 'Customer', 19.1738, -96.1342],
        ['C10', 'Chihuahua', 'Customer', 28.6353, -106.0889],
        ['C11', 'Acapulco', 'Customer', 16.8531, -99.8237],
        ['C12', 'San Luis Potosi', 'Customer', 22.1565, -100.9855],
        ['C13', 'Tuxtla Gutierrez', 'Customer', 16.7528, -93.1152],
        ['C14', 'Aguascalientes', 'Customer', 21.8818, -102.2916],
        ['C15', 'Hermosillo', 'Customer', 29.0729, -110.9559],
        ['C16', 'Belize City', 'Customer', 17.5046, -88.1962],
        ['C17', 'Guatemala City', 'Customer', 14.6349, -90.5069],
        ['C18', 'Tampico', 'Customer', 22.2331, -97.8611],
        ['C19', 'Mazatlan', 'Customer', 23.2494, -106.4111],
        ['C20', 'Morelia', 'Customer', 19.7060, -101.1950],
        ['W1', 'Existing DC - Queretaro', 'Warehouse', 20.6296, -100.4068],
    ]

    for row in sample_locations:
        ws.append(row)
    style_header(ws)
    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width = 22

    # -- Flows sheet with sample data --
    ws2 = wb.create_sheet('Flows')
    ws2.append(['origin_id', 'destination_id', 'volume', 'product'])

    sample_flows = [
        ['S1', 'C1', 12000, 'Product A'], ['S1', 'C4', 8500, 'Product A'],
        ['S1', 'C5', 15000, 'Product B'], ['S1', 'C10', 9200, 'Product A'],
        ['S1', 'C12', 6800, 'Product B'], ['S1', 'C14', 4500, 'Product A'],
        ['S1', 'C15', 7300, 'Product B'], ['S1', 'C18', 5100, 'Product A'],
        ['S1', 'C19', 3900, 'Product B'],
        ['S2', 'C1', 10000, 'Product A'], ['S2', 'C4', 7200, 'Product B'],
        ['S2', 'C6', 5600, 'Product A'], ['S2', 'C11', 4800, 'Product B'],
        ['S2', 'C14', 3200, 'Product A'], ['S2', 'C19', 6100, 'Product A'],
        ['S2', 'C20', 8900, 'Product B'],
        ['S3', 'C1', 14000, 'Product A'], ['S3', 'C2', 9500, 'Product B'],
        ['S3', 'C3', 7800, 'Product A'], ['S3', 'C7', 6300, 'Product B'],
        ['S3', 'C8', 8100, 'Product A'], ['S3', 'C9', 11000, 'Product B'],
        ['S3', 'C13', 4200, 'Product A'], ['S3', 'C16', 3500, 'Product B'],
        ['S3', 'C17', 2800, 'Product A'],
        ['W1', 'C1', 5000, 'Product A'], ['W1', 'C6', 4300, 'Product B'],
        ['W1', 'C12', 3800, 'Product A'],
    ]

    for row in sample_flows:
        ws2.append(row)
    style_header(ws2)
    for col in ws2.columns:
        ws2.column_dimensions[col[0].column_letter].width = 18

    # -- Instructions sheet --
    ws3 = wb.create_sheet('Instructions')
    instructions = [
        ['COG Analysis – Data Template Instructions'],
        [''],
        ['LOCATIONS SHEET:'],
        ['  id          – Unique identifier for each location (text or number)'],
        ['  name        – Descriptive name for the location'],
        ['  type        – One of: Supplier, Customer, Warehouse'],
        ['  latitude    – Decimal latitude (e.g. 19.4326)'],
        ['  longitude   – Decimal longitude (e.g. -99.1332)'],
        [''],
        ['FLOWS SHEET:'],
        ['  origin_id      – Must match an id from the Locations sheet'],
        ['  destination_id – Must match an id from the Locations sheet'],
        ['  volume         – Numeric flow volume (units, weight, etc.)'],
        ['  product        – Product name or category (optional)'],
        [''],
        ['NOTES:'],
        ['  - The optimizer finds optimal Center of Gravity locations for'],
        ['    distribution centers that minimize total weighted distance.'],
        ['  - Customer/Demand locations are used as demand points.'],
        ['  - Supplier/Plant locations are used as supply points.'],
        ['  - Warehouse locations represent existing facilities.'],
    ]
    for row in instructions:
        ws3.append(row)
    ws3['A1'].font = Font(bold=True, size=13)
    for r in range(3, len(instructions) + 1):
        ws3[f'A{r}'].font = note_font
    ws3.column_dimensions['A'].width = 65

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return send_file(buf, as_attachment=True,
                     download_name='COG_Analysis_Template.xlsx',
                     mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')


@app.route('/api/sample', methods=['GET'])
def load_sample():
    """Load built-in sample data for quick demo."""
    sample_locations = [
        {'id': 'S1', 'name': 'Monterrey Plant', 'type': 'Supplier', 'latitude': 25.6866, 'longitude': -100.3161},
        {'id': 'S2', 'name': 'Guadalajara Plant', 'type': 'Supplier', 'latitude': 20.6597, 'longitude': -103.3496},
        {'id': 'S3', 'name': 'Puebla Factory', 'type': 'Supplier', 'latitude': 19.0414, 'longitude': -98.2063},
        {'id': 'C1', 'name': 'Mexico City', 'type': 'Customer', 'latitude': 19.4326, 'longitude': -99.1332},
        {'id': 'C2', 'name': 'Cancun', 'type': 'Customer', 'latitude': 21.1619, 'longitude': -86.8515},
        {'id': 'C3', 'name': 'Merida', 'type': 'Customer', 'latitude': 20.9674, 'longitude': -89.5926},
        {'id': 'C4', 'name': 'Leon', 'type': 'Customer', 'latitude': 21.1221, 'longitude': -101.6860},
        {'id': 'C5', 'name': 'Tijuana', 'type': 'Customer', 'latitude': 32.5149, 'longitude': -117.0382},
        {'id': 'C6', 'name': 'Queretaro', 'type': 'Customer', 'latitude': 20.5888, 'longitude': -100.3899},
        {'id': 'C7', 'name': 'Oaxaca', 'type': 'Customer', 'latitude': 17.0732, 'longitude': -96.7266},
        {'id': 'C8', 'name': 'Villahermosa', 'type': 'Customer', 'latitude': 17.9893, 'longitude': -92.9475},
        {'id': 'C9', 'name': 'Veracruz', 'type': 'Customer', 'latitude': 19.1738, 'longitude': -96.1342},
        {'id': 'C10', 'name': 'Chihuahua', 'type': 'Customer', 'latitude': 28.6353, 'longitude': -106.0889},
        {'id': 'C11', 'name': 'Acapulco', 'type': 'Customer', 'latitude': 16.8531, 'longitude': -99.8237},
        {'id': 'C12', 'name': 'San Luis Potosi', 'type': 'Customer', 'latitude': 22.1565, 'longitude': -100.9855},
        {'id': 'C13', 'name': 'Tuxtla Gutierrez', 'type': 'Customer', 'latitude': 16.7528, 'longitude': -93.1152},
        {'id': 'C14', 'name': 'Aguascalientes', 'type': 'Customer', 'latitude': 21.8818, 'longitude': -102.2916},
        {'id': 'C15', 'name': 'Hermosillo', 'type': 'Customer', 'latitude': 29.0729, 'longitude': -110.9559},
        {'id': 'C16', 'name': 'Belize City', 'type': 'Customer', 'latitude': 17.5046, 'longitude': -88.1962},
        {'id': 'C17', 'name': 'Guatemala City', 'type': 'Customer', 'latitude': 14.6349, 'longitude': -90.5069},
        {'id': 'C18', 'name': 'Tampico', 'type': 'Customer', 'latitude': 22.2331, 'longitude': -97.8611},
        {'id': 'C19', 'name': 'Mazatlan', 'type': 'Customer', 'latitude': 23.2494, 'longitude': -106.4111},
        {'id': 'C20', 'name': 'Morelia', 'type': 'Customer', 'latitude': 19.7060, 'longitude': -101.1950},
        {'id': 'W1', 'name': 'Existing DC - Queretaro', 'type': 'Warehouse', 'latitude': 20.6296, 'longitude': -100.4068},
    ]

    sample_flows = [
        {'origin_id': 'S1', 'destination_id': 'C1', 'volume': 12000, 'product': 'Product A'},
        {'origin_id': 'S1', 'destination_id': 'C4', 'volume': 8500, 'product': 'Product A'},
        {'origin_id': 'S1', 'destination_id': 'C5', 'volume': 15000, 'product': 'Product B'},
        {'origin_id': 'S1', 'destination_id': 'C10', 'volume': 9200, 'product': 'Product A'},
        {'origin_id': 'S1', 'destination_id': 'C12', 'volume': 6800, 'product': 'Product B'},
        {'origin_id': 'S1', 'destination_id': 'C14', 'volume': 4500, 'product': 'Product A'},
        {'origin_id': 'S1', 'destination_id': 'C15', 'volume': 7300, 'product': 'Product B'},
        {'origin_id': 'S1', 'destination_id': 'C18', 'volume': 5100, 'product': 'Product A'},
        {'origin_id': 'S1', 'destination_id': 'C19', 'volume': 3900, 'product': 'Product B'},
        {'origin_id': 'S2', 'destination_id': 'C1', 'volume': 10000, 'product': 'Product A'},
        {'origin_id': 'S2', 'destination_id': 'C4', 'volume': 7200, 'product': 'Product B'},
        {'origin_id': 'S2', 'destination_id': 'C6', 'volume': 5600, 'product': 'Product A'},
        {'origin_id': 'S2', 'destination_id': 'C11', 'volume': 4800, 'product': 'Product B'},
        {'origin_id': 'S2', 'destination_id': 'C14', 'volume': 3200, 'product': 'Product A'},
        {'origin_id': 'S2', 'destination_id': 'C19', 'volume': 6100, 'product': 'Product A'},
        {'origin_id': 'S2', 'destination_id': 'C20', 'volume': 8900, 'product': 'Product B'},
        {'origin_id': 'S3', 'destination_id': 'C1', 'volume': 14000, 'product': 'Product A'},
        {'origin_id': 'S3', 'destination_id': 'C2', 'volume': 9500, 'product': 'Product B'},
        {'origin_id': 'S3', 'destination_id': 'C3', 'volume': 7800, 'product': 'Product A'},
        {'origin_id': 'S3', 'destination_id': 'C7', 'volume': 6300, 'product': 'Product B'},
        {'origin_id': 'S3', 'destination_id': 'C8', 'volume': 8100, 'product': 'Product A'},
        {'origin_id': 'S3', 'destination_id': 'C9', 'volume': 11000, 'product': 'Product B'},
        {'origin_id': 'S3', 'destination_id': 'C13', 'volume': 4200, 'product': 'Product A'},
        {'origin_id': 'S3', 'destination_id': 'C16', 'volume': 3500, 'product': 'Product B'},
        {'origin_id': 'S3', 'destination_id': 'C17', 'volume': 2800, 'product': 'Product A'},
        {'origin_id': 'W1', 'destination_id': 'C1', 'volume': 5000, 'product': 'Product A'},
        {'origin_id': 'W1', 'destination_id': 'C6', 'volume': 4300, 'product': 'Product B'},
        {'origin_id': 'W1', 'destination_id': 'C12', 'volume': 3800, 'product': 'Product A'},
    ]

    _store('locations', sample_locations)
    _store('flows', sample_flows)
    _store('optimization_result', None)

    return jsonify(
        locations=sample_locations,
        flows=sample_flows,
        message=f'Loaded {len(sample_locations)} sample locations and {len(sample_flows)} sample flows.'
    )


if __name__ == '__main__':
    app.run(debug=True, port=5000)
