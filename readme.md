# Multi-Product Logistics Distribution Optimizer

A desktop application built with **PyQt5** and **Gurobi** for solving advanced multi-product transportation and logistics optimization problems.

The application helps determine the optimal distribution of finished products from multiple factories to multiple warehouses while minimizing transportation costs and respecting capacity constraints.

## Features

### Optimization

- Multi-product transportation planning
- Cost minimization using the Gurobi Optimizer
- Factory production constraints
- Warehouse demand constraints
- Vehicle/trip capacity constraints
- Automatic balancing using dummy sources or destinations when supply and demand differ

### User Interface

- Modern PyQt5 graphical interface
- Dynamic problem size configuration
- Multiple products supported simultaneously
- Interactive result visualization
- Product-specific allocation analysis

### Data Management

- Excel template generation
- Excel import functionality
- CSV export of optimization results
- Built-in example dataset for testing

### Visualization

- Allocation charts per product
- Cost summaries
- Factory cost breakdowns
- Balancing information display
- Detailed allocation matrices

---

## Problem Description

The application solves a transportation problem where:

- Factories produce multiple products.
- Warehouses require specific quantities of each product.
- Transportation costs vary depending on the factory-warehouse route.
- Additional distance/trip costs can be included.
- Factory shipment capacities are considered.

The objective is to minimize:

Total Cost = Unit Transportation Cost + Distance/Trip Cost

subject to:

- Supply constraints
- Demand constraints
- Capacity constraints

---

## Technologies Used

- Python 3
- PyQt5
- Gurobi Optimizer
- NumPy
- Pandas
- Matplotlib
- OpenPyXL

---

## Installation

### 1. Clone the repository

```bash
git clone https://github.com/your-username/logistics-distribution-optimizer.git
cd logistics-distribution-optimizer
```

### 2. Install dependencies

```bash
pip install pyqt5 pandas numpy matplotlib openpyxl gurobipy
```

### 3. Configure Gurobi

A valid Gurobi license is required.

Follow the official installation guide:

https://www.gurobi.com/documentation/

### 4. Run the application

```bash
python main.py
```

---

## Input Data

### Cost Matrices

For each product:

- Unit transportation costs
- Distance/trip costs

### Supply Matrix

Production quantities for each factory and product.

### Demand Matrix

Required quantities for each warehouse and product.

### Capacity Table

Maximum quantity transported per trip for each factory.

---

## Excel Import Format

The application supports importing data using structured Excel files containing:

```text
#COST_P1
...

#DISTANCE_P1
...

#SUPPLY
...

#DEMAND
...

#CAPACITY
...
```

You can generate a compatible template directly from the application.

---

## Optimization Model

Decision Variable:

```text
x(i,j)
```

Quantity shipped from factory i to warehouse j.

Objective:

```text
Minimize
Σ(Unit Cost × Quantity)
+
Σ(Distance Cost × Number of Trips)
```

Subject to:

```text
Supply constraints
Demand constraints
Capacity constraints
```

The model is solved using the Gurobi Mixed Integer Programming (MIP) solver.

---

## Results

The application provides:

- Optimal allocations
- Total logistics cost
- Cost per product
- Cost per factory
- Allocation matrices
- Graphical distribution charts
- CSV export of results

---

## Example Use Cases

- Supply chain optimization
- Distribution network planning
- Manufacturing logistics
- Warehouse replenishment
- Transportation cost analysis
- Operations research projects
- Academic transportation problem studies

---

## Author

Developed as an Operations Research and Logistics Optimization project using Python, PyQt5, and Gurobi.
