

import sys, os, csv, math
from functools import partial
from PyQt5.QtWidgets import (QApplication,QMainWindow,QWidget,QLabel,QSpinBox,QPushButton,
    QTableWidget,QTableWidgetItem,QVBoxLayout,QHBoxLayout,QMessageBox,QFileDialog,
    QHeaderView,QGroupBox,QGridLayout,QTextEdit,QTabWidget,QLineEdit,QSizePolicy,
    QScrollArea,QSlider,QProgressDialog,QDialog)
from PyQt5.QtCore import Qt, QThread, pyqtSignal, QObject
from PyQt5.QtGui import QFont
import pandas as pd
import matplotlib
matplotlib.use('Qt5Agg')
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
import matplotlib.pyplot as plt
import numpy as np


class SolveWorker(QObject):
    finished = pyqtSignal(dict)
    failed = pyqtSignal(str)

    def __init__(self, costs_all, distance_costs_all, supply, demand, capacities, product_names):
        super().__init__()
        self.costs_all = costs_all
        self.distance_costs_all = distance_costs_all
        self.supply = supply
        self.demand = demand
        self.capacities = capacities
        self.product_names = product_names

    def run(self):
        try:
            m = len(self.supply)
            p = len(self.costs_all)
            n = len(self.demand)
            total_cost = 0.0
            per = []
            allocs = []

            for idx in range(p):
                name = self.product_names[idx] if idx < len(self.product_names) else f"P{idx+1}"
                costs = self.costs_all[idx]
                distance_costs = self.distance_costs_all[idx]
                sup = [self.supply[i][idx] for i in range(m)]
                dem = [self.demand[j][idx] for j in range(n)]
                alloc, cost, balanced = solve_transport(costs, distance_costs, sup, dem, self.capacities)
                allocs.append(alloc)
                per.append({"name": name, "alloc": alloc, "cost": cost, "balanced": balanced, "costs": costs, "distance_costs": distance_costs})
                total_cost += cost

            last_result = {
                "names": [x["name"] for x in per],
                "allocations": allocs,
                "per": per,
                "total_cost": total_cost,
                "capacities": self.capacities,
            }

            lines = [
                "=== Résultats de la Distribution Multi-produits ===",
                "",
                f"Usines : {m}, Entrepôts : {n}, Produits : {p}",
                "",
                f"Coût total agrégé : {total_cost:.6f}",
                "",
                "Coûts par produit:",
            ]
            for idx, info in enumerate(per):
                lines.append(f"  Produit {idx+1} ({info['name']}): {info['cost']:.6f}")

            per_products_payload = []
            for idx, info in enumerate(per):
                alloc = info["alloc"]
                costs = info["costs"]
                distance_costs = info["distance_costs"]
                m2 = len(alloc)
                n2 = len(alloc[0]) if m2 > 0 else 0
                product_lines = [f"Produit: {info['name']}", f"Coût: {info['cost']:.6f}"]
                if info["balanced"].get("added_dummy_source"):
                    product_lines.append("NOTE: une usine fictive (Réserve) a été ajoutée.")
                if info["balanced"].get("added_dummy_destination"):
                    product_lines.append("NOTE: un entrepôt fictif (Excédent) a été ajouté.")
                product_lines.append("")
                product_lines.append("Allocations (format: montant(trajets)):")

                header = ["U\\E"] + [f"E{j+1}" for j in range(n2)]
                product_lines.append("\t".join(header))

                station_total_rides = {}
                station_total_cost = {}
                html_rows = []
                station_unit_cost = {}
                station_distance_cost = {}
                for i in range(m2):
                    cap_cond = i < len(self.capacities) and self.capacities[i] > 0
                    station_total_rides[i] = 0.0
                    station_cost = 0.0
                    unit_cost_sum = 0.0
                    dist_cost_sum = 0.0

                    station_label = "Réserve" if (info["balanced"].get("dummy_source_idx") == i) else f"U{i+1}"
                    row_vals = []
                    html_cells = []
                    for j in range(n2):
                        amount = alloc[i][j]
                        if cap_cond and amount > 0:
                            rides_int = math.ceil(amount / self.capacities[i])
                            disp = f"{amount:.4f}({rides_int}r)"
                            station_total_rides[i] += rides_int
                            u_cost = costs[i][j] * amount if i < len(costs) and j < len(costs[0]) else 0
                            d_cost = distance_costs[i][j] * rides_int if i < len(distance_costs) and j < len(distance_costs[0]) else 0
                            unit_cost_sum += u_cost
                            dist_cost_sum += d_cost
                            station_cost += u_cost + d_cost
                        else:
                            disp = f"{amount:.4f}"
                            u_cost = costs[i][j] * amount if i < len(costs) and j < len(costs[0]) else 0
                            unit_cost_sum += u_cost
                            station_cost += u_cost
                        row_vals.append(disp)
                        if abs(amount) > 1e-12:
                            html_cells.append(f"<td style='color:#194de6;font-weight:600;padding:4px 10px;text-align:center;white-space:nowrap;min-width:72px'>{disp}</td>")
                        else:
                            html_cells.append(f"<td style='color:#1a2a4a;padding:4px 10px;text-align:center;white-space:nowrap;min-width:72px'>{disp}</td>")
                    station_unit_cost[i] = unit_cost_sum
                    station_distance_cost[i] = dist_cost_sum
                    station_total_cost[i] = station_cost
                    product_lines.append("\t".join([station_label] + row_vals))
                    html_rows.append("<tr>" + f"<th style='background:#e6f1ff;color:#071127;padding:4px 8px'>{station_label}</th>" + "".join(html_cells) + "</tr>")

                html_table = [
                    "<div style='font-family:Segoe UI, sans-serif;'>",
                    f"<h3 style='margin:4px 0;color:#071127'>{info['name']}</h3>",
                    f"<p style='margin:2px 0;color:#071127'>Coût: {info['cost']:.6f}</p>",
                ]
                if info["balanced"].get("added_dummy_source"):
                    html_table.append("<p style='color:#cc7a00;margin:2px 0'>NOTE: une usine fictive (Réserve) a été ajoutée.</p>")
                if info["balanced"].get("added_dummy_destination"):
                    html_table.append("<p style='color:#cc7a00;margin:2px 0'>NOTE: un entrepôt fictif (Excédent) a été ajouté.</p>")
                html_table.append("<p style='margin:8px 0 4px 0;color:#071127'>Allocations (format: montant(trajets)):</p>")
                header_cells = "".join([f"<th style='background:#e6f1ff;color:#071127;padding:4px 10px;min-width:72px;white-space:nowrap'>E{j+1}</th>" for j in range(n2)])
                html_table.append("<table style='border-collapse:collapse;background:#f8fbff;border:1px solid #cfe0ff; width:auto;'>")
                html_table.append("<tr><th style='background:#e6f1ff;color:#071127;padding:4px 10px;min-width:72px;white-space:nowrap'>U\\E</th>" + header_cells + "</tr>")
                html_table.extend(html_rows)
                html_table.append("</table>")

                product_lines.append("")
                product_lines.append("Coût par usine:")
                for i in range(m2):
                    station_label = "Réserve" if (info["balanced"].get("dummy_source_idx") == i) else f"U{i+1}"
                    product_lines.append(f"  {station_label}: {station_total_cost[i]:.6f} (Unité: {station_unit_cost[i]:.6f}, Distance: {station_distance_cost[i]:.6f})")
                product_lines.append("")

                html_table.append("<p style='margin:8px 0 2px 0;color:#071127'>Coût par usine:</p>")
                html_table.append("<ul style='margin:0 0 6px 16px;color:#071127'>" + "".join([f"<li>{'Réserve' if (info['balanced'].get('dummy_source_idx') == i) else f'U{i+1}'}: {station_total_cost[i]:.6f} <span style='color:#666'>(Unité: {station_unit_cost[i]:.6f}, Distance: {station_distance_cost[i]:.6f})</span></li>" for i in range(m2)]) + "</ul>")
                html_table.append("</div>")

                per_products_payload.append({"name": info["name"], "text": "\n".join(product_lines), "html": "".join(html_table)})

            self.finished.emit({
                "summary_text": "\n".join(lines),
                "per_products": per_products_payload,
                "last_result": last_result,
            })
        except Exception as e:
            self.failed.emit(str(e))


class ImportWorker(QObject):
    finished = pyqtSignal(dict)
    failed = pyqtSignal(str)

    def __init__(self, path):
        super().__init__()
        self.path = path

    def run(self):
        try:
            df = pd.read_excel(self.path, header=None).fillna("")
            rows = df.values.tolist()
            cost_blocks = []
            distance_cost_blocks = []
            current_cost = None
            current_distance = None
            supply = []
            demand = []
            capacities = []
            mode = None

            for row in rows:
                first = str(row[0]).strip()
                if first.startswith("#COST"):
                    if current_cost is not None:
                        cost_blocks.append(current_cost)
                    current_cost = []
                    mode = "COST"
                    continue
                elif first.startswith("#DISTANCE"):
                    if current_distance is not None:
                        distance_cost_blocks.append(current_distance)
                    current_distance = []
                    mode = "DISTANCE"
                    continue
                elif first == "#SUPPLY":
                    if current_cost is not None:
                        cost_blocks.append(current_cost)
                    if current_distance is not None:
                        distance_cost_blocks.append(current_distance)
                    current_cost = None
                    current_distance = None
                    mode = "SUPPLY"
                    continue
                elif first == "#DEMAND":
                    mode = "DEMAND"
                    continue
                elif first == "#CAPACITY":
                    mode = "CAPACITY"
                    continue
                if mode == "COST":
                    if any(str(x).strip() for x in row):
                        current_cost.append(row)
                elif mode == "DISTANCE":
                    if any(str(x).strip() for x in row):
                        current_distance.append(row)
                elif mode == "SUPPLY":
                    supply.append(row)
                elif mode == "DEMAND":
                    demand.append(row)
                elif mode == "CAPACITY":
                    capacities.append(row)

            if current_cost is not None:
                cost_blocks.append(current_cost)
            if current_distance is not None:
                distance_cost_blocks.append(current_distance)

            num_products = len(cost_blocks)
            if num_products == 0:
                raise ValueError("Aucun bloc #COST trouvé dans Excel.")

            cost_data = cost_blocks[0]
            num_sources = len(cost_data) - 1
            num_destinations = len(cost_data[0]) - 1
            if num_sources <= 0 or num_destinations <= 0:
                raise ValueError("Dimensions de matrice de coûts invalides dans Excel.")

            self.finished.emit({
                "cost_blocks": cost_blocks,
                "distance_cost_blocks": distance_cost_blocks,
                "supply": supply,
                "demand": demand,
                "capacities": capacities,
                "num_products": num_products,
                "num_sources": num_sources,
                "num_destinations": num_destinations,
            })
        except Exception as e:
            self.failed.emit(str(e))


class ResultWindow(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Résultats de la résolution")
        self.resize(1100, 700)
        
        
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.setContentsMargins(15, 15, 15, 15)
        
        
        top_bar = QHBoxLayout()
        title_label = QLabel("📊 Résultats de l'optimisation")
        title_label.setStyleSheet("font-size: 18px; font-weight: bold; color: #071127;")
        top_bar.addWidget(title_label)
        top_bar.addStretch()
        
        self.export_btn = QPushButton("💾 Exporter (CSV)")
        self.export_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #3b73ff, stop:1 #194de6);
                color: white;
                border-radius: 6px;
                padding: 8px 16px;
                font-weight: bold;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #4a82ff, stop:1 #2a5df0);
            }
        """)
        top_bar.addWidget(self.export_btn)
        layout.addLayout(top_bar)
        
        
        top_summary_row = QHBoxLayout()

        summary_group = QGroupBox("Résumé général")
        summary_group.setStyleSheet("""
            QGroupBox {
                background: #f8fbff;
                border: 2px solid #cfe0ff;
                border-radius: 10px;
                padding: 15px;
                font-weight: bold;
                font-size: 14px;
                color: #071127;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px;
            }
        """)
        summary_layout = QVBoxLayout(summary_group)
        
        self.summary = QTextEdit()
        self.summary.setReadOnly(True)
        self.summary.setLineWrapMode(QTextEdit.NoWrap)
        self.summary.setStyleSheet("""
            QTextEdit {
                background: white;
                border: 1px solid #e0e0e0;
                border-radius: 6px;
                padding: 10px;
                font-family: 'Consolas', 'Courier New', monospace;
                font-size: 11px;
            }
        """)
        summary_layout.addWidget(self.summary)
        summary_group.setMaximumHeight(200)

        
        balance_group = QGroupBox("Équilibrage (fictifs)")
        balance_group.setStyleSheet("""
            QGroupBox {
                background: #f8fbff;
                border: 2px solid #cfe0ff;
                border-radius: 10px;
                padding: 15px;
                font-weight: bold;
                font-size: 14px;
                color: #071127;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px;
            }
        """)
        balance_layout = QVBoxLayout(balance_group)
        self.balance_text = QTextEdit()
        self.balance_text.setReadOnly(True)
        self.balance_text.setLineWrapMode(QTextEdit.NoWrap)
        self.balance_text.setStyleSheet("""
            QTextEdit {
                background: white;
                border: 1px solid #e0e0e0;
                border-radius: 6px;
                padding: 10px;
                font-family: 'Consolas', 'Courier New', monospace;
                font-size: 11px;
            }
        """)
        balance_layout.addWidget(self.balance_text)
        balance_group.setMaximumHeight(200)

        
        top_summary_row.addWidget(summary_group, stretch=1)
        top_summary_row.addWidget(balance_group, stretch=1)
        layout.addLayout(top_summary_row)
        
        
        viz_group = QGroupBox("Visualisation des allocations par produit")
        viz_group.setStyleSheet("""
            QGroupBox {
                background: #f8fbff;
                border: 2px solid #cfe0ff;
                border-radius: 10px;
                padding: 15px;
                font-weight: bold;
                font-size: 14px;
                color: #071127;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px;
            }
        """)
        viz_layout = QVBoxLayout(viz_group)
        
        
        from PyQt5.QtWidgets import QComboBox
        selector_layout = QHBoxLayout()
        selector_label = QLabel("Sélectionner le produit :")
        selector_label.setStyleSheet("font-size: 12px; color: #071127; font-weight: normal;")
        selector_layout.addWidget(selector_label)
        
        self.product_selector = QComboBox()
        self.product_selector.setStyleSheet("""
            QComboBox {
                background: white;
                border: 1px solid #cfe0ff;
                border-radius: 6px;
                padding: 6px 10px;
                font-size: 11px;
                min-width: 150px;
            }
            QComboBox:hover {
                border: 1px solid #3b73ff;
            }
            QComboBox::drop-down {
                border: none;
            }
        """)
        self.product_selector.currentIndexChanged.connect(self._on_product_changed)
        selector_layout.addWidget(self.product_selector)
        selector_layout.addStretch()
        viz_layout.addLayout(selector_layout)
        
        self.figure = Figure(figsize=(10, 4))
        self.canvas = FigureCanvas(self.figure)
        self.canvas.setStyleSheet("background: white; border-radius: 6px;")
        viz_layout.addWidget(self.canvas)
        layout.addWidget(viz_group, stretch=1)
        
        self.last_result = None
        self.per_products = []

    def attach_export(self, handler):
        try:
            self.export_btn.clicked.disconnect()
        except Exception:
            pass
        self.export_btn.clicked.connect(handler)

    def set_results(self, summary_text, per_products, last_result=None):
        self.summary.setPlainText(summary_text or "")
        self.last_result = last_result
        self.per_products = per_products
        
        self._update_balance_section()
        
        
        self.product_selector.blockSignals(True)
        self.product_selector.clear()
        if last_result:
            names = last_result.get("names", [])
            for idx, name in enumerate(names):
                self.product_selector.addItem(name, idx)
        self.product_selector.blockSignals(False)
        
        
        if last_result and self.product_selector.count() > 0:
            self._create_visualization(0)
    
    def _on_product_changed(self, index):
        """Called when user selects a different product"""
        if index >= 0 and self.last_result:
            self._create_visualization(index)

    def _update_balance_section(self):
        """Populate the balancing info section indicating dummy sources/destinations used per product."""
        if not self.last_result:
            self.balance_text.setPlainText("")
            return
        per_list = self.last_result.get("per", [])
        lines = ["Équilibrage du problème:", ""]
        any_dummy = False
        for idx, info in enumerate(per_list):
            name = info.get("name", f"P{idx+1}")
            added_src = info.get("balanced", {}).get("added_dummy_source")
            added_dst = info.get("balanced", {}).get("added_dummy_destination")
            if added_src:
                lines.append(f"  ⚠ Produit {idx+1} ({name}): Usine fictive (Réserve) ajoutée")
                any_dummy = True
            if added_dst:
                lines.append(f"  ⚠ Produit {idx+1} ({name}): Entrepôt fictif (Excédent) ajouté")
                any_dummy = True
        if not any_dummy:
            lines.append("  ✓ Aucune source ou destination fictive nécessaire")
        self.balance_text.setPlainText("\n".join(lines))

    def _create_visualization(self, product_idx):
        """Create a stacked bar chart showing allocations per destination for selected product"""
        self.figure.clear()
        ax = self.figure.add_subplot(111)
        
        if not self.last_result:
            ax.text(0.5, 0.5, 'Aucune allocation à visualiser', 
                   ha='center', va='center', transform=ax.transAxes,
                   fontsize=12, color='#666')
            self.canvas.draw()
            return
        
        allocations = self.last_result.get("allocations", [])
        names = self.last_result.get("names", [])
        per_products = self.last_result.get("per", [])
        
        if product_idx >= len(allocations):
            ax.text(0.5, 0.5, 'Produit non trouvé', 
                   ha='center', va='center', transform=ax.transAxes,
                   fontsize=12, color='#666')
            self.canvas.draw()
            return
        
        
        alloc = allocations[product_idx]
        product_name = names[product_idx] if product_idx < len(names) else f"P{product_idx+1}"
        balanced = per_products[product_idx].get("balanced", {}) if product_idx < len(per_products) else {}
        
        dummy_src = balanced.get("dummy_source_idx", -1)
        dummy_dst = balanced.get("dummy_dest_idx", -1)
        
        m_current = len(alloc)
        n_current = len(alloc[0]) if m_current > 0 else 0
        
        
        if balanced.get("added_dummy_source"):
            m_current -= 1
        if balanced.get("added_dummy_destination"):
            n_current -= 1
        
        if m_current == 0 or n_current == 0:
            ax.text(0.5, 0.5, 'Aucune allocation valide', 
                   ha='center', va='center', transform=ax.transAxes,
                   fontsize=12, color='#666')
            self.canvas.draw()
            return
        
        
        allocation_matrix = []
        source_labels = []
        
        for i in range(len(alloc)):
            if i == dummy_src:
                continue
            row_data = []
            for j in range(len(alloc[i])):
                if j == dummy_dst:
                    continue
                row_data.append(alloc[i][j])
            allocation_matrix.append(row_data)
            source_labels.append(f'U{i+1}')
        
        allocation_matrix = np.array(allocation_matrix)
        destinations = [f'E{j+1}' for j in range(n_current)]
        x_pos = np.arange(n_current)
        
        
        colors = plt.cm.Set3(np.linspace(0, 1, m_current))
        
        
        bottom = np.zeros(n_current)
        
        for i in range(m_current):
            quantities = allocation_matrix[i]
            ax.bar(x_pos, quantities, bottom=bottom, color=colors[i], 
                  edgecolor='white', linewidth=2, label=source_labels[i])
            bottom += quantities
        
        
        ax.set_xlabel('Destinations (Entrepôts)', fontsize=12, fontweight='bold', color='#071127')
        ax.set_ylabel('Quantité allouée', fontsize=12, fontweight='bold', color='#071127')
        ax.set_title(f'Distribution - {product_name}', 
                    fontsize=14, fontweight='bold', color='#071127', pad=20)
        ax.set_xticks(x_pos)
        ax.set_xticklabels(destinations, fontsize=11)
        ax.legend(title='Source', loc='upper right', framealpha=0.95, 
                 title_fontsize=10, fontsize=9)
        ax.grid(axis='y', alpha=0.25, linestyle='--', linewidth=0.8)
        ax.set_axisbelow(True)
        
        
        for i in range(m_current):
            for j in range(n_current):
                value = allocation_matrix[i][j]
                if value > 0.5:
                    
                    y_base = sum(allocation_matrix[k][j] for k in range(i))
                    y_pos = y_base + value / 2
                    ax.text(j, y_pos, f'{value:.0f}', 
                           ha='center', va='center', fontsize=9, 
                           fontweight='bold', color='#333')
        
        
        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)
        ax.spines['left'].set_color('#ccc')
        ax.spines['bottom'].set_color('#ccc')
        
        self.figure.subplots_adjust(left=0.08, right=0.96, top=0.93, bottom=0.12)
        self.canvas.draw()


try:
    import gurobipy as gp
    from gurobipy import GRB
except Exception as e:
    raise RuntimeError("Gurobi est requis. Installez gurobipy (pip install gurobipy) et assurez-vous que la licence est configurée.") from e

def solve_transport(costs, distance_costs, supply, demand, capacities=None):
    m,n = len(supply), len(demand)
    balanced = {"added_dummy_source": False, "added_dummy_destination": False, "dummy_source_idx": -1, "dummy_dest_idx": -1}
    cs = [row[:] for row in costs]
    dc = [row[:] for row in distance_costs]
    s = supply[:]; d = demand[:]
    
    if capacities is not None and len(capacities) == m:
        for i in range(m):
            if capacities[i] > 0:
                cs[i] = [cs[i][j] for j in range(n)]
    
    if abs(sum(s)-sum(d))>1e-9:
        if sum(s)<sum(d):
            cs.append([0.0]*n); dc.append([0.0]*n); s.append(sum(d)-sum(s)); balanced["dummy_source_idx"]=m; m+=1; balanced["added_dummy_source"]=True
        else:
            for r in cs: r.append(0.0)
            for r in dc: r.append(0.0)
            d.append(sum(s)-sum(d)); balanced["dummy_dest_idx"]=n; n+=1; balanced["added_dummy_destination"]=True
    
    model = gp.Model(); model.setParam('OutputFlag',0)
    x = {(i,j): model.addVar(lb=0.0) for i in range(m) for j in range(n)}

    for i in range(m):
        model.addConstr(sum(x[i,j] for j in range(n)) <= s[i])
        if capacities is not None and i < len(capacities) and capacities[i] > 0:
            for j in range(n):
                model.addConstr(x[i,j] <= s[i])

    for j in range(n): model.addConstr(sum(x[i,j] for i in range(m)) == d[j])

    obj_expr = 0
    for i in range(m):
        for j in range(n):
            if capacities is not None and i < len(capacities) and capacities[i] > 0:
                cap = capacities[i]
                rides_var = model.addVar(lb=0.0, vtype=GRB.INTEGER)
                model.addConstr(rides_var * cap >= x[i,j])
                obj_expr += cs[i][j] * x[i,j] + dc[i][j] * rides_var
            else:
                obj_expr += cs[i][j] * x[i][j]

    model.setObjective(obj_expr, GRB.MINIMIZE)
    model.optimize()
    if model.status!=GRB.OPTIMAL: raise Exception("Gurobi not optimal")
    alloc = [[x[i,j].X for j in range(n)] for i in range(m)]
    return alloc, model.objVal, balanced

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Logistique — Distribution de produits finis (Avancé)")
        self.resize(1200,800)
        self._build_ui()
        self.last_result=None
        self.solve_thread=None
        self.solve_worker=None
        self.import_thread=None
        self.import_worker=None
        self.progress_dialog=None
        self.result_window=None
        self.create_tables()

    def _build_ui(self):
        self.setStyleSheet("""
            QMainWindow{background:#071127}
            QLabel#title{color:#e6f1ff;font-weight:700;font-size:18px}
            QGroupBox{background:#f8fbff;border-radius:10px;padding:8px}
            QGroupBox::title{color:#071127;font-weight:700}
            QPushButton{background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #3b73ff, stop:1 #194de6); color:white; border-radius:8px; padding:8px 12px}
            QPushButton#alt{background:transparent;color:#071127;border:1px solid #cfe0ff;border-radius:8px;padding:6px}
            QTextEdit{background:white;border-radius:8px;padding:8px}
            QTabBar::tab{background:#f7fafc;padding:6px 8px;border-top-left-radius:6px;border-top-right-radius:6px;margin-right:4px}
            QTableWidget{background:white;border-radius:6px}
        """)
        c = QWidget(); self.setCentralWidget(c); root = QVBoxLayout(c)
        hdr = QHBoxLayout(); root.addLayout(hdr)
        t = QLabel("Optimisation Logistique — Distribution de produits finis"); t.setObjectName("title"); t.setFont(QFont("Segoe UI",18)); hdr.addWidget(t); hdr.addStretch()
        G = QGroupBox("Taille du problème & import/export"); root.addWidget(G); g=QGridLayout(G)
        g.addWidget(QLabel("Usines (m):"),0,0); self.spin_m=QSpinBox(); self.spin_m.setRange(1,200); self.spin_m.setValue(3); g.addWidget(self.spin_m,0,1)
        g.addWidget(QLabel("Entrepôts (n):"),0,2); self.spin_n=QSpinBox(); self.spin_n.setRange(1,200); self.spin_n.setValue(4); g.addWidget(self.spin_n,0,3)
        g.addWidget(QLabel("Produits (p):"),0,4); self.spin_p=QSpinBox(); self.spin_p.setRange(1,50); self.spin_p.setValue(2); g.addWidget(self.spin_p,0,5)
        btn = QPushButton("Créer / Réinitialiser les tableaux"); btn.clicked.connect(self.create_tables); g.addWidget(btn,0,6)
        self.btn_import_xl = QPushButton("Importer Excel"); self.btn_import_xl.clicked.connect(self.import_excel); g.addWidget(self.btn_import_xl,0,7)
        self.btn_template = QPushButton("Générer modèle Excel"); self.btn_template.clicked.connect(self.generate_excel_template); g.addWidget(self.btn_template,0,8)
        g.addWidget(QLabel("Ajustement rapide:"),1,0)
        self.s_m=QSlider(Qt.Horizontal); self.s_m.setRange(1,50); self.s_m.setValue(3); self.s_m.valueChanged.connect(lambda v:self.spin_m.setValue(v)); self.spin_m.valueChanged.connect(lambda v:self.s_m.setValue(v)); g.addWidget(self.s_m,1,1,1,2)
        self.s_n=QSlider(Qt.Horizontal); self.s_n.setRange(1,50); self.s_n.setValue(4); self.s_n.valueChanged.connect(lambda v:self.spin_n.setValue(v)); self.spin_n.valueChanged.connect(lambda v:self.s_n.setValue(v)); g.addWidget(self.s_n,1,3,1,2)
        self.s_p=QSlider(Qt.Horizontal); self.s_p.setRange(1,20); self.s_p.setValue(2); self.s_p.valueChanged.connect(lambda v:self.spin_p.setValue(v)); self.spin_p.valueChanged.connect(lambda v:self.s_p.setValue(v)); g.addWidget(self.s_p,1,5,1,2)
        mid = QHBoxLayout(); root.addLayout(mid,stretch=1)
        left = QVBoxLayout(); mid.addLayout(left,3)
        cg = QGroupBox("Matrices de coûts (par produit)"); left.addWidget(cg); cl=QVBoxLayout(cg)
        cost_layout = QHBoxLayout(); cl.addLayout(cost_layout)
        
        unit_cost_section = QVBoxLayout(); cost_layout.addLayout(unit_cost_section)
        unit_cost_section.addWidget(QLabel("Coût unitaire (par produit)"))
        scr_unit = QScrollArea(); scr_unit.setWidgetResizable(True); unit_cost_section.addWidget(scr_unit)
        cont_unit = QWidget(); scr_unit.setWidget(cont_unit); contlay_unit = QVBoxLayout(cont_unit)
        self.cost_tabs = QTabWidget(); contlay_unit.addWidget(self.cost_tabs)
        
        dist_cost_section = QVBoxLayout(); cost_layout.addLayout(dist_cost_section)
        dist_cost_section.addWidget(QLabel("Coût distance (par trajet)"))
        scr_dist = QScrollArea(); scr_dist.setWidgetResizable(True); dist_cost_section.addWidget(scr_dist)
        cont_dist = QWidget(); scr_dist.setWidget(cont_dist); contlay_dist = QVBoxLayout(cont_dist)
        self.distance_cost_tabs = QTabWidget(); contlay_dist.addWidget(self.distance_cost_tabs)
        sd = QGroupBox("Production & Demande (par colonne de produit)"); left.addWidget(sd); sdl=QHBoxLayout(sd)
        sup_v=QVBoxLayout(); sdl.addLayout(sup_v); sup_v.addWidget(QLabel("Production")); self.supply_table=QTableWidget(); sup_v.addWidget(self.supply_table)
        dem_v=QVBoxLayout(); sdl.addLayout(dem_v); dem_v.addWidget(QLabel("Demande")); self.demand_table=QTableWidget(); dem_v.addWidget(self.demand_table)
        cap_v=QVBoxLayout(); sdl.addLayout(cap_v); cap_v.addWidget(QLabel("Capacité par trajet")); self.capacity_table=QTableWidget(); self.capacity_table.setMaximumWidth(150); cap_v.addWidget(self.capacity_table)
        row = QHBoxLayout(); left.addLayout(row); bx=QPushButton("Charger exemple"); bx.clicked.connect(self.load_example); row.addWidget(bx); solve=QPushButton("Résoudre"); solve.clicked.connect(self.on_solve); row.addWidget(solve)
        
        self.result_text = QTextEdit(); self.result_text.hide(); self.result_tabs = QTabWidget(); self.result_tabs.hide()

    def create_tables(self):
        m,n,p = self.spin_m.value(), self.spin_n.value(), self.spin_p.value()
        self.product_names = [f"P{i+1}" for i in range(p)]
        self.cost_tabs.clear(); self.cost_tables=[]
        self.distance_cost_tabs.clear(); self.distance_cost_tables=[]
        for idx in range(p):
            tab = QWidget(); lay=QVBoxLayout(tab)
            row = QHBoxLayout(); lay.addLayout(row)
            row.addWidget(QLabel("Nom du produit:")); edit=QLineEdit(self.product_names[idx]); edit.editingFinished.connect(partial(self._set_name,idx,edit)); row.addWidget(edit); row.addStretch()
            tbl=QTableWidget(); tbl.setRowCount(m); tbl.setColumnCount(n); tbl.setHorizontalHeaderLabels([f"E{j+1}" for j in range(n)]); tbl.setVerticalHeaderLabels([f"U{i+1}" for i in range(m)]); tbl.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch); tbl.verticalHeader().setSectionResizeMode(QHeaderView.Stretch)
            for i in range(m):
                for j in range(n):
                    it=QTableWidgetItem("0"); it.setTextAlignment(Qt.AlignCenter); tbl.setItem(i,j,it)
            lay.addWidget(tbl); self.cost_tabs.addTab(tab,self.product_names[idx]); self.cost_tables.append(tbl)
            
            dist_tab = QWidget(); dist_lay=QVBoxLayout(dist_tab)
            dist_tbl=QTableWidget(); dist_tbl.setRowCount(m); dist_tbl.setColumnCount(n); dist_tbl.setHorizontalHeaderLabels([f"E{j+1}" for j in range(n)]); dist_tbl.setVerticalHeaderLabels([f"U{i+1}" for i in range(m)]); dist_tbl.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch); dist_tbl.verticalHeader().setSectionResizeMode(QHeaderView.Stretch)
            for i in range(m):
                for j in range(n):
                    it=QTableWidgetItem("0"); it.setTextAlignment(Qt.AlignCenter); dist_tbl.setItem(i,j,it)
            dist_lay.addWidget(dist_tbl); self.distance_cost_tabs.addTab(dist_tab,self.product_names[idx]); self.distance_cost_tables.append(dist_tbl)
        
        self.supply_table.setRowCount(m); self.supply_table.setColumnCount(p); self.supply_table.setHorizontalHeaderLabels(self.product_names); self.supply_table.setVerticalHeaderLabels([f"U{i+1}" for i in range(m)]); self.supply_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        for i in range(m):
            for j in range(p):
                it=QTableWidgetItem("0"); it.setTextAlignment(Qt.AlignCenter); self.supply_table.setItem(i,j,it)
        self.demand_table.setRowCount(n); self.demand_table.setColumnCount(p); self.demand_table.setHorizontalHeaderLabels(self.product_names); self.demand_table.setVerticalHeaderLabels([f"E{j+1}" for j in range(n)]); self.demand_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        for i in range(n):
            for j in range(p):
                it=QTableWidgetItem("0"); it.setTextAlignment(Qt.AlignCenter); self.demand_table.setItem(i,j,it)
        
        self.capacity_table.setRowCount(m); self.capacity_table.setColumnCount(1); self.capacity_table.setHorizontalHeaderLabels(["Capacité"]); self.capacity_table.setVerticalHeaderLabels([f"U{i+1}" for i in range(m)]); self.capacity_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        for i in range(m):
            it=QTableWidgetItem("999999"); it.setTextAlignment(Qt.AlignCenter); self.capacity_table.setItem(i,0,it)
        
        self.result_tabs.clear()
        for idx in range(p):
            tab = QWidget(); l=QVBoxLayout(tab); txt=QTextEdit(); txt.setReadOnly(True); txt.setLineWrapMode(QTextEdit.NoWrap); txt.setPlainText("Aucune résolution encore"); l.addWidget(txt); self.result_tabs.addTab(tab,self.product_names[idx])

    def _set_name(self,idx,edit):
        name = edit.text().strip() or f"P{idx+1}"; self.product_names[idx]=name; self.cost_tabs.setTabText(idx,name); self.distance_cost_tabs.setTabText(idx,name); self.result_tabs.setTabText(idx,name); self.supply_table.setHorizontalHeaderItem(idx,QTableWidgetItem(name)); self.demand_table.setHorizontalHeaderItem(idx,QTableWidgetItem(name))

    def _read_costs(self):
        mats=[]
        for tbl in self.cost_tables:
            m,n=tbl.rowCount(),tbl.columnCount(); mat=[[0.0]*n for _ in range(m)]
            for i in range(m):
                for j in range(n):
                    txt = tbl.item(i,j).text() if tbl.item(i,j) else "0"
                    try: mat[i][j]=float(txt)
                    except: mat[i][j]=float('inf')
            mats.append(mat)
        return mats
    
    def _read_distance_costs(self):
        mats=[]
        for tbl in self.distance_cost_tables:
            m,n=tbl.rowCount(),tbl.columnCount(); mat=[[0.0]*n for _ in range(m)]
            for i in range(m):
                for j in range(n):
                    txt = tbl.item(i,j).text() if tbl.item(i,j) else "0"
                    try: mat[i][j]=float(txt)
                    except: mat[i][j]=0.0
            mats.append(mat)
        return mats

    def _read_sd(self):
        m = self.supply_table.rowCount(); p = self.supply_table.columnCount(); n = self.demand_table.rowCount()
        sup = [[0.0]*p for _ in range(m)]; dem = [[0.0]*p for _ in range(n)]
        for i in range(m):
            for j in range(p):
                txt = self.supply_table.item(i,j).text() if self.supply_table.item(i,j) else "0"
                try: sup[i][j] = float(txt)
                except: sup[i][j] = 0.0
        for i in range(n):
            for j in range(p):
                txt = self.demand_table.item(i,j).text() if self.demand_table.item(i,j) else "0"
                try: dem[i][j] = float(txt)
                except: dem[i][j] = 0.0
        return sup, dem

    def _read_capacities(self):
        m = self.capacity_table.rowCount()
        capacities = []
        for i in range(m):
            txt = self.capacity_table.item(i,0).text() if self.capacity_table.item(i,0) else "999999"
            try: capacities.append(float(txt))
            except: capacities.append(999999.0)
        return capacities

    def _validate_inputs(self, costs_all, distance_costs_all, supply, demand, capacities):
        errors = []
        m = len(supply); n = len(demand); p = len(costs_all)
        
        
        for p_idx, costs in enumerate(costs_all):
            for i in range(len(costs)):
                for j in range(len(costs[i])):
                    cval = costs[i][j]
                    if not math.isfinite(cval):
                        errors.append(f"Coût unitaire non valide pour P{p_idx+1} U{i+1}->E{j+1} (non numérique)")
                    elif cval <= 0:
                        errors.append(f"Coût unitaire doit être > 0 pour P{p_idx+1} U{i+1}->E{j+1}: {cval}")
        
        
        for p_idx, distance_costs in enumerate(distance_costs_all):
            for i in range(len(distance_costs)):
                for j in range(len(distance_costs[i])):
                    dcval = distance_costs[i][j]
                    if not math.isfinite(dcval):
                        errors.append(f"Coût distance non valide pour P{p_idx+1} U{i+1}->E{j+1} (non numérique)")
                    elif dcval < 0:
                        errors.append(f"Coût distance ne peut pas être négatif pour P{p_idx+1} U{i+1}->E{j+1}: {dcval}")
        
        
        for i in range(m):
            for p_idx in range(p):
                sval = supply[i][p_idx]
                if sval < 0:
                    errors.append(f"Production ne peut pas être négative à U{i+1} pour P{p_idx+1}: {sval}")
        
        
        for j in range(n):
            for p_idx in range(p):
                dval = demand[j][p_idx]
                if dval < 0:
                    errors.append(f"Demande ne peut pas être négative à E{j+1} pour P{p_idx+1}: {dval}")
        
        
        for p_idx in range(p):
            total_sup = sum(supply[i][p_idx] for i in range(m))
            total_dem = sum(demand[j][p_idx] for j in range(n))
            if total_sup == 0 and total_dem > 0:
                errors.append(f"Production totale nulle pour P{p_idx+1} alors que la demande est {total_dem}")
            if total_dem == 0 and total_sup > 0:
                errors.append(f"Demande totale nulle pour P{p_idx+1} alors que la production est {total_sup}")
        
        
        for i, cap in enumerate(capacities):
            if not math.isfinite(cap):
                errors.append(f"Capacité invalide pour U{i+1}: {cap} (non numérique)")
            elif cap <= 0:
                errors.append(f"Capacité doit être > 0 pour U{i+1}: {cap}")
        
        return errors

    def _show_progress(self, title, message):
        
        dlg = QProgressDialog(message, None, 0, 0, self)
        dlg.setWindowTitle(title)
        dlg.setCancelButton(None)
        dlg.setWindowModality(Qt.ApplicationModal)
        dlg.setAutoReset(False)
        dlg.setAutoClose(False)
        dlg.show()
        QApplication.processEvents()
        self.progress_dialog = dlg
        return dlg

    def _close_progress(self):
        if self.progress_dialog:
            self.progress_dialog.close()
            self.progress_dialog = None

    def on_solve(self):
        try:
            costs_all = self._read_costs()
            distance_costs_all = self._read_distance_costs()
            supply, demand = self._read_sd()
            capacities = self._read_capacities()
            validation_errors = self._validate_inputs(costs_all, distance_costs_all, supply, demand, capacities)
            if validation_errors:
                msg = "\n".join(validation_errors[:10])
                if len(validation_errors) > 10:
                    msg += f"\n... {len(validation_errors)-10} autres erreurs"
                raise ValueError(msg)

            dlg = self._show_progress("Résolution", "Résolution avec Gurobi en cours...")
            self.solve_thread = QThread()
            self.solve_worker = SolveWorker(costs_all, distance_costs_all, supply, demand, capacities, self.product_names)
            self.solve_worker.moveToThread(self.solve_thread)
            self.solve_thread.started.connect(self.solve_worker.run)
            self.solve_worker.finished.connect(self._on_solve_finished)
            self.solve_worker.failed.connect(self._on_solve_failed)
            self.solve_worker.finished.connect(self.solve_thread.quit)
            self.solve_worker.failed.connect(self.solve_thread.quit)
            self.solve_thread.finished.connect(self.solve_thread.deleteLater)
            self.solve_worker.finished.connect(self.solve_worker.deleteLater)
            self.solve_worker.failed.connect(self.solve_worker.deleteLater)
            self.solve_thread.start()
        except ValueError as e:
            QMessageBox.critical(self, "Erreur de saisie", str(e))
        except RuntimeError as e:
            QMessageBox.critical(self, "Erreur de solveur", str(e))
        except Exception as e:
            QMessageBox.critical(self, "Erreur de résolution", str(e))

    def _on_solve_finished(self, payload):
        self._close_progress()
        self.last_result = payload.get("last_result")
        self.result_text.setPlainText(payload.get("summary_text", ""))
        per_products = payload.get("per_products", [])
        for idx, info in enumerate(per_products):
            if idx < self.result_tabs.count():
                preview = self.result_tabs.widget(idx).layout().itemAt(0).widget()
                if info.get("html"):
                    preview.setHtml(info.get("html"))
                else:
                    preview.setPlainText(info.get("text", ""))
                self.result_tabs.setTabText(idx, info.get("name", f"P{idx+1}"))

        if self.result_window is None:
            self.result_window = ResultWindow(self)
        self.result_window.attach_export(self.export_allocations)
        self.result_window.set_results(payload.get("summary_text", ""), per_products, payload.get("last_result"))
        self.result_window.showMaximized()
        self.result_window.raise_()
        self.result_window.activateWindow()

    def _on_solve_failed(self, message):
        self._close_progress()
        QMessageBox.critical(self, "Erreur de résolution", message)

    def export_allocations(self):
        if not self.last_result:
            QMessageBox.information(self,"Aucun résultat","Résolvez d'abord un problème."); return
        path, _ = QFileDialog.getSaveFileName(self,"Enregistrer allocations CSV","","Fichiers CSV (*.csv);;Tous les fichiers (*)")
        if not path: return
        try:
            with open(path,'w',newline='',encoding='utf-8-sig') as f:
                w=csv.writer(f); w.writerow(["Export d'allocations multi-produits"]); w.writerow([])
                for idx,name in enumerate(self.last_result["names"]):
                    w.writerow([f"Produit: {name}"])
                    alloc = self.last_result["allocations"][idx]
                    per_list = self.last_result.get("per", [])
                    balanced = per_list[idx].get("balanced", {}) if idx < len(per_list) else {}
                    if not alloc:
                        w.writerow(["(pas d'allocation)"]); w.writerow([]); continue
                    m = len(alloc); n = len(alloc[0])
                    
                    headers = []
                    for j in range(n):
                        if balanced.get("added_dummy_destination") and j == balanced.get("dummy_dest_idx", -1):
                            headers.append("Excédent")
                        else:
                            headers.append(f"E{j+1}")
                    w.writerow(["Usine/Entrepôt"] + headers)
                    
                    for i in range(m):
                        if balanced.get("added_dummy_source") and i == balanced.get("dummy_source_idx", -1):
                            row_label = "Réserve"
                        else:
                            row_label = f"U{i+1}"
                        w.writerow([row_label] + [f"{alloc[i][j]:.10g}" for j in range(n)])
                    w.writerow([])
                w.writerow(["Coût total agrégé", f"{self.last_result['total_cost']:.10g}"])
            QMessageBox.information(self,"Enregistré",f"Allocations exportées vers:\n{path}")
        except Exception as e:
            QMessageBox.critical(self,"Erreur d'enregistrement",str(e))

    def load_example(self):
        
        self.spin_m.blockSignals(True); self.spin_n.blockSignals(True); self.spin_p.blockSignals(True)
        self.spin_m.setValue(3); self.spin_n.setValue(4); self.spin_p.setValue(2)
        self.spin_m.blockSignals(False); self.spin_n.blockSignals(False); self.spin_p.blockSignals(False)
        
        self.create_tables()
        
        c1 = [[8,6,10,9],[9,7,4,2],[3,4,2,5]]
        c2 = [[5,4,8,6],[6,5,3,3],[4,2,1,3]]
        d1 = [[10,15,20,18],[12,14,16,10],[8,11,13,15]]
        d2 = [[9,13,17,14],[11,12,14,9],[7,10,12,13]]
        for prod_idx,tbl in enumerate(self.cost_tables):
            mat = c1 if prod_idx==0 else c2
            for i in range(tbl.rowCount()):
                for j in range(tbl.columnCount()):
                    if i < len(mat) and j < len(mat[0]):
                        tbl.item(i,j).setText(str(mat[i][j]))
                    else:
                        tbl.item(i,j).setText("0")
        for prod_idx,tbl in enumerate(self.distance_cost_tables):
            mat = d1 if prod_idx==0 else d2
            for i in range(tbl.rowCount()):
                for j in range(tbl.columnCount()):
                    if i < len(mat) and j < len(mat[0]):
                        tbl.item(i,j).setText(str(mat[i][j]))
                    else:
                        tbl.item(i,j).setText("0")
        productions = [[35,20],[50,40],[40,35]]
        for i in range(self.supply_table.rowCount()):
            for j in range(self.supply_table.columnCount()):
                val = str(productions[i][j]) if i < len(productions) and j < len(productions[0]) else "0"
                self.supply_table.item(i,j).setText(val)
        demands_p1 = [30,20,40,35]; demands_p2 = [25,20,25,20]
        for dest in range(self.demand_table.rowCount()):
            if self.demand_table.columnCount()>0: self.demand_table.item(dest,0).setText(str(demands_p1[dest]) if dest < len(demands_p1) else "0")
            if self.demand_table.columnCount()>1: self.demand_table.item(dest,1).setText(str(demands_p2[dest]) if dest < len(demands_p2) else "0")
        
        capacities = [25, 30, 20]
        for i in range(self.capacity_table.rowCount()):
            if i < len(capacities):
                self.capacity_table.item(i,0).setText(str(capacities[i]))
            else:
                self.capacity_table.item(i,0).setText("999999")

    def import_excel(self):
        path, _ = QFileDialog.getOpenFileName(self, "Importer Excel", "", "Fichiers Excel (*.xlsx *.xls)")
        if not path:
            return

        self._show_progress("Import", "Import du fichier Excel...")
        self.import_thread = QThread()
        self.import_worker = ImportWorker(path)
        self.import_worker.moveToThread(self.import_thread)
        self.import_thread.started.connect(self.import_worker.run)
        self.import_worker.finished.connect(self._on_import_finished)
        self.import_worker.failed.connect(self._on_import_failed)
        self.import_worker.finished.connect(self.import_thread.quit)
        self.import_worker.failed.connect(self.import_thread.quit)
        self.import_thread.finished.connect(self.import_thread.deleteLater)
        self.import_worker.finished.connect(self.import_worker.deleteLater)
        self.import_worker.failed.connect(self.import_worker.deleteLater)
        self.import_thread.start()

    def _apply_import_payload(self, payload):
        cost_blocks = payload.get("cost_blocks", [])
        distance_cost_blocks = payload.get("distance_cost_blocks", [])
        supply = payload.get("supply", [])
        demand = payload.get("demand", [])
        capacities = payload.get("capacities", [])
        num_products = payload.get("num_products", 0)
        num_sources = payload.get("num_sources", 0)
        num_destinations = payload.get("num_destinations", 0)

        self.spin_p.blockSignals(True); self.spin_m.blockSignals(True); self.spin_n.blockSignals(True)
        self.spin_p.setValue(num_products); self.spin_m.setValue(num_sources); self.spin_n.setValue(num_destinations)
        self.spin_p.blockSignals(False); self.spin_m.blockSignals(False); self.spin_n.blockSignals(False)
        self.create_tables()

        for p_idx, block in enumerate(cost_blocks):
            if p_idx >= len(self.cost_tables):
                break
            table = self.cost_tables[p_idx]
            for i in range(1, len(block)):
                for j in range(1, len(block[0])):
                    item = QTableWidgetItem(str(block[i][j]))
                    item.setTextAlignment(Qt.AlignCenter)
                    table.setItem(i - 1, j - 1, item)
        
        for p_idx, block in enumerate(distance_cost_blocks):
            if p_idx >= len(self.distance_cost_tables):
                break
            table = self.distance_cost_tables[p_idx]
            for i in range(1, len(block)):
                for j in range(1, len(block[0])):
                    item = QTableWidgetItem(str(block[i][j]))
                    item.setTextAlignment(Qt.AlignCenter)
                    table.setItem(i - 1, j - 1, item)

        for i in range(1, len(supply)):
            for j in range(1, len(supply[0])):
                item = QTableWidgetItem(str(supply[i][j]))
                item.setTextAlignment(Qt.AlignCenter)
                if i - 1 < self.supply_table.rowCount() and j - 1 < self.supply_table.columnCount():
                    self.supply_table.setItem(i - 1, j - 1, item)

        for i in range(1, len(demand)):
            for j in range(1, len(demand[0])):
                item = QTableWidgetItem(str(demand[i][j]))
                item.setTextAlignment(Qt.AlignCenter)
                if i - 1 < self.demand_table.rowCount() and j - 1 < self.demand_table.columnCount():
                    self.demand_table.setItem(i - 1, j - 1, item)

        if capacities:
            for i in range(1, len(capacities)):
                if len(capacities[i]) > 1:
                    try:
                        cap_val = float(capacities[i][1])
                        item = QTableWidgetItem(str(cap_val))
                        item.setTextAlignment(Qt.AlignCenter)
                        if i - 1 < self.capacity_table.rowCount():
                            self.capacity_table.setItem(i - 1, 0, item)
                    except:
                        pass

    def _on_import_finished(self, payload):
        self._close_progress()
        try:
            self._apply_import_payload(payload)
            QMessageBox.information(self, "Succès", "Fichier Excel importé correctement.")
        except Exception as e:
            QMessageBox.warning(self, "Erreur d'import", str(e))

    def _on_import_failed(self, message):
        self._close_progress()
        QMessageBox.warning(self, "Erreur d'import", message)

    def generate_excel_template(self):
        from openpyxl import Workbook
        from PyQt5.QtWidgets import QFileDialog
        m = self.spin_m.value(); n = self.spin_n.value(); p = self.spin_p.value()
        wb = Workbook(); ws = wb.active; row = 1
        
        
        costs_all = self._read_costs()
        distance_costs_all = self._read_distance_costs()
        supply, demand = self._read_sd()
        capacities = self._read_capacities()
        
        for pi in range(p):
            ws.cell(row=row, column=1, value=f"#COST_P{pi+1}"); row += 1
            ws.cell(row=row, column=1, value="")
            [ws.cell(row=row, column=2 + j, value=f"E{j+1}") for j in range(n)]; row += 1
            for i in range(m):
                ws.cell(row=row, column=1, value=f"U{i+1}")
                for j in range(n):
                    cost_val = costs_all[pi][i][j] if pi < len(costs_all) and i < len(costs_all[pi]) and j < len(costs_all[pi][i]) else 0
                    ws.cell(row=row, column=2 + j, value=cost_val)
                row += 1
            row += 1
            ws.cell(row=row, column=1, value=f"#DISTANCE_P{pi+1}"); row += 1
            ws.cell(row=row, column=1, value="")
            [ws.cell(row=row, column=2 + j, value=f"E{j+1}") for j in range(n)]; row += 1
            for i in range(m):
                ws.cell(row=row, column=1, value=f"U{i+1}")
                for j in range(n):
                    dist_val = distance_costs_all[pi][i][j] if pi < len(distance_costs_all) and i < len(distance_costs_all[pi]) and j < len(distance_costs_all[pi][i]) else 0
                    ws.cell(row=row, column=2 + j, value=dist_val)
                row += 1
            row += 1
        ws.cell(row=row, column=1, value="#SUPPLY"); row += 1
        ws.cell(row=row, column=1, value="")
        [ws.cell(row=row, column=2 + pi, value=f"P{pi+1}") for pi in range(p)]; row += 1
        for i in range(m):
            ws.cell(row=row, column=1, value=f"U{i+1}")
            for pi in range(p):
                supply_val = supply[i][pi] if i < len(supply) and pi < len(supply[i]) else 0
                ws.cell(row=row, column=2 + pi, value=supply_val)
            row += 1
        row += 2
        ws.cell(row=row, column=1, value="#DEMAND"); row += 1
        ws.cell(row=row, column=1, value="")
        [ws.cell(row=row, column=2 + pi, value=f"P{pi+1}") for pi in range(p)]; row += 1
        for j in range(n):
            ws.cell(row=row, column=1, value=f"E{j+1}")
            for pi in range(p):
                demand_val = demand[j][pi] if j < len(demand) and pi < len(demand[j]) else 0
                ws.cell(row=row, column=2 + pi, value=demand_val)
            row += 1
        row += 2
        ws.cell(row=row, column=1, value="#CAPACITY"); row += 1
        ws.cell(row=row, column=1, value=""); ws.cell(row=row, column=2, value="Limite"); row += 1
        for i in range(m):
            capacity_val = capacities[i] if i < len(capacities) else 999999
            ws.cell(row=row, column=1, value=f"U{i+1}"); ws.cell(row=row, column=2, value=capacity_val); row += 1
        file_path, _ = QFileDialog.getSaveFileName(self, "Enregistrer modèle Excel", "modele_distribution.xlsx", "Fichiers Excel (*.xlsx)")
        if file_path: wb.save(file_path); self.statusBar().showMessage(f"Modèle enregistré vers: {file_path}", 5000)

if __name__=="__main__":
    app = QApplication(sys.argv)
    w = MainWindow(); w.showMaximized()
    sys.exit(app.exec_())
