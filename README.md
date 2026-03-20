# COG Analysis – Supply Chain Network Optimizer

A web application for **Center of Gravity (COG)** analysis that helps optimize supply chain network design by finding optimal facility locations that minimize total weighted transportation distance.

## Features

- **Interactive Map** – Visualize suppliers, customers, warehouses, and optimized COG sites on a Leaflet map with product flow lines
- **COG Optimization** – Weighted k-means algorithm with k-means++ initialization to find optimal distribution center locations
- **XLSX Import/Export** – Upload input data from Excel and export full results including COG sites, optimized flows, and summary
- **Adjustable Node Sizes** – Separate size controls for each node type (Supplier, Customer, Warehouse, COG)
- **Proportional Flow Lines** – Line thickness scales with flow volume for immediate visual insight
- **Layer Toggles** – Show/hide original flows, optimized flows, and labels independently
- **Sample Data** – Built-in Mexico/Central America sample dataset for quick demo

## Quick Start

```bash
# Install dependencies
pip install -r requirements.txt

# Run the application
python app.py
```

Open **http://localhost:5000** in your browser.

## Input Data Format (XLSX)

The application expects an Excel file with two sheets:

### Sheet 1: "Locations"
| Column    | Description                                      |
|-----------|--------------------------------------------------|
| id        | Unique identifier                                |
| name      | Location name                                    |
| type      | `Supplier`, `Customer`, or `Warehouse`           |
| latitude  | Decimal latitude                                 |
| longitude | Decimal longitude                                |

### Sheet 2: "Flows"
| Column         | Description                            |
|----------------|----------------------------------------|
| origin_id      | Must match an id from Locations        |
| destination_id | Must match an id from Locations        |
| volume         | Flow volume (units, weight, etc.)      |
| product        | Product name/category (optional)       |

> Download the built-in template from the app for a pre-filled example.

## How It Works

1. **Upload** your data or load the sample dataset
2. **Select** the number of COG sites (1–20)
3. **Run** the optimizer – it uses weighted k-means clustering with haversine distance
4. **Analyze** results on the map and in the summary panel
5. **Export** results to XLSX for further analysis
