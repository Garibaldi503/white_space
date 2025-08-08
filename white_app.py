# app.py
# -*- coding: utf-8 -*-
import io
import os
import numpy as np
import pandas as pd
import streamlit as st
import plotly.express as px
from plotly import graph_objects as go

# PDF (ReportLab)
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer,
    HRFlowable
)

# =========================
# App Config
# =========================
st.set_page_config(page_title="Strategic Inventory Opportunity Report", layout="wide")

# =========================
# Brand / Company Info
# =========================
BRAND_NAVY = "#005b96"     # Navy
BRAND_BLUE = "#0072c6"     # Secondary blue
BRAND_GOLD = "#d4af37"     # Gold
BRAND_BG   = "#ffffff"

COMPANY_NAME = "Real Analytics 101"
COMPANY_WEBSITE = "https://realanalytics101.co.za"
COMPANY_EMAIL = "promotions@realanalytics101.co.za"
COMPANY_PHONE = ""  # e.g. "+27 82 123 4567" (optional)

def try_read_logo_bytes(default_path="logo.png"):
    """Auto-load logo.png if present on disk."""
    try:
        with open(default_path, "rb") as f:
            return f.read()
    except Exception:
        return None

# =========================
# Plotly Brand Template
# =========================
PLOTLY_LAYOUT = dict(
    font=dict(family="Inter, Segoe UI, Roboto, Arial", size=13),
    paper_bgcolor=BRAND_BG,
    plot_bgcolor=BRAND_BG,
    title=dict(font=dict(color=BRAND_NAVY)),
    legend=dict(title=None),
    colorway=["#005b96","#0072c6","#d4af37","#6c757d","#17a2b8","#28a745","#ffc107","#dc3545"]
)
px.defaults.template = go.layout.Template(layout=PLOTLY_LAYOUT)

# =========================
# Light CSS for branding
# =========================
def inject_brand_css():
    st.markdown(
        f"""
        <style>
        .brand-header {{
            width: 100%;
            background: linear-gradient(90deg, {BRAND_NAVY} 0%, {BRAND_BLUE} 100%);
            color: white;
            border-radius: 16px;
            padding: 14px 18px;
            margin-bottom: 10px;
            display: flex;
            gap: 14px;
            align-items: center;
        }}
        .brand-title {{
            margin: 0;
            font-weight: 700;
            letter-spacing: .2px;
        }}
        .brand-sub {{
            margin: 0;
            opacity: .95;
        }}
        .stDownloadButton > button {{
            border-radius: 10px;
            border: 1px solid {BRAND_NAVY}20;
            box-shadow: 0 2px 6px rgba(0,0,0,.04);
        }}
        .stButton > button {{
            background-color: {BRAND_NAVY};
            color: white;
            border-radius: 10px;
            border: 0;
        }}
        .stButton > button:hover {{
            background-color: {BRAND_BLUE};
        }}
        h2, .stMarkdown h2 {{ color: {BRAND_GOLD} !important; }}
        h3, .stMarkdown h3 {{ color: {BRAND_NAVY} !important; }}
        </style>
        """,
        unsafe_allow_html=True,
    )

def header(logo_bytes: bytes | None):
    left, right = st.columns([1,6], gap="small")
    with left:
        if logo_bytes:
            st.image(logo_bytes, use_container_width=True)
        else:
            st.markdown(
                f"""
                <div style="width:100%;aspect-ratio:1.2/1;background:{BRAND_BG};
                     border:2px solid {BRAND_NAVY};border-radius:12px;
                     display:flex;align-items:center;justify-content:center;color:{BRAND_NAVY};font-weight:700;">
                    LOGO
                </div>
                """,
                unsafe_allow_html=True,
            )
    with right:
        st.markdown(
            f"""
            <div class="brand-header">
              <div>
                <h2 class="brand-title">Strategic Inventory Opportunity Report</h2>
                <p class="brand-sub">White Space • Stock Turn vs Margin • Price Elasticity • Supplier Risk</p>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

inject_brand_css()

# =========================
# Sidebar: Inputs & Controls
# =========================
st.caption("")  # tighten spacing

with st.sidebar:
    st.header("Brand & Demo")
    logo_file = st.file_uploader("Upload logo (PNG/JPG)", type=["png","jpg","jpeg"])
    use_demo = st.toggle("Use Sample Demo Data", value=True, help="Turn on for instant demo with generated data.")

    st.header("⬆️ Upload files (demo off)")
    store_file = st.file_uploader("Store Data (CSV)", type=["csv"],
        help="Columns: SKU, Description, Category, Units_Sold, Avg_Stock, Sell_Price, Cost_Price")
    comp_file  = st.file_uploader("Competitor Data (CSV)", type=["csv"],
        help="Columns: SKU, Description, Category, Competitor_Sales")
    sales_file = st.file_uploader("Sales History for PED (CSV) — optional", type=["csv"],
        help="Columns: SKU, Date, Units, Price")
    supplier_file = st.file_uploader("Supplier Performance (CSV) — optional", type=["csv"],
        help="Either: Supplier, On_Time(0/1), Stockout_Lost_Sales OR Supplier, Reliability, Lost_Sales")

    st.header("⚙️ Settings")
    turn_threshold   = st.number_input("Target Stock Turn (per year)", 1.0, 20.0, 6.0, 0.5)
    margin_threshold = st.number_input("Target Margin %", 1.0, 80.0, 25.0, 1.0)
    price_step_pct   = st.number_input("Elasticity price change step (%)", 1, 20, 5, 1)
    min_price_points = st.number_input("Min price points per SKU (PED)", 3, 50, 5, 1)

logo_bytes = (logo_file.read() if logo_file else try_read_logo_bytes())

# =========================
# Helpers
# =========================
def _df_has_cols(df: pd.DataFrame, required: set, label: str):
    missing = required - set(df.columns)
    if missing:
        st.error(f"❌ {label}: missing columns: {sorted(list(missing))}")
        return False
    return True

def classify_quadrant(turn, margin, t_thr, m_thr):
    if (turn >= t_thr) and (margin >= m_thr):
        return "⭐ Star"
    elif (turn >= t_thr) and (margin < m_thr):
        return "⚡ Volume Driver"
    elif (turn < t_thr) and (margin >= m_thr):
        return "💎 Niche Profit"
    else:
        return "🛑 Cash Drain"

def to_csv_bytes(df: pd.DataFrame):
    return df.to_csv(index=False).encode("utf-8")

def build_pdf_bytes(
    kpis: dict,
    ws_df: pd.DataFrame,
    quad_summary: pd.DataFrame,
    ped_df: pd.DataFrame = None,
    sup_df: pd.DataFrame = None,
    logo_bytes: bytes | None = None,
    company_name: str = COMPANY_NAME,
    company_website: str = COMPANY_WEBSITE,
    company_email: str = COMPANY_EMAIL,
    company_phone: str | None = COMPANY_PHONE,
):
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=32, rightMargin=32, topMargin=42, bottomMargin=36
    )

    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="Small", parent=styles['Normal'], fontSize=9, leading=12))
    styles.add(ParagraphStyle(name="GoldH2", parent=styles['Heading2'], textColor=BRAND_GOLD))
    styles.add(ParagraphStyle(name="NavyH3", parent=styles['Heading3'], textColor=BRAND_NAVY))

    elements = []

    # Branded header bar
    elements.append(HRFlowable(color=colors.HexColor(BRAND_NAVY), width="100%", thickness=5))
    elements.append(Spacer(1, 6))

    # Logo
    if logo_bytes:
        from reportlab.platypus import Image as RLImage
        elements.append(RLImage(io.BytesIO(logo_bytes), width=80, height=80, kind='proportional'))
        elements.append(Spacer(1, 6))

    # Title
    elements.append(Paragraph("Strategic Inventory Opportunity — Integrated Executive Summary", styles['GoldH2']))
    elements.append(Paragraph("White Space • Stock Turn vs Margin • Price Elasticity • Supplier Risk", styles['Small']))
    elements.append(Spacer(1, 8))
    elements.append(HRFlowable(color=colors.HexColor(BRAND_BLUE), width="100%", thickness=1.2))
    elements.append(Spacer(1, 10))

    # KPI header
    kpi_cols = ["Total Active SKUs","White Space SKUs","Est. Sales Uplift",
                "Cash Release (Clearance)","Profit Uplift (Pricing)","Top Supplier Risk"]
    kpi_vals = [kpis.get("total_skus","-"), kpis.get("ws_skus","-"), kpis.get("ws_uplift","-"),
                kpis.get("cash_release","-"), kpis.get("profit_uplift","-"), kpis.get("top_supplier_risk","-")]
    kpi_tbl = Table([kpi_cols, kpi_vals], colWidths=[80, 90, 100, 100, 100, 110])
    kpi_tbl.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor(BRAND_NAVY)),
        ('TEXTCOLOR', (0,0), (-1,0), colors.white),
        ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
        ('ALIGN', (0,0), (-1,0), 'CENTER'),
        ('ALIGN', (0,1), (-1,1), 'CENTER'),
        ('GRID', (0,0), (-1,-1), 0.25, colors.grey),
        ('BACKGROUND', (0,1), (-1,1), colors.whitesmoke),
    ]))
    elements.append(kpi_tbl)
    elements.append(Spacer(1, 10))

    def box_header(txt):
        return Table([[txt]], colWidths=[520], style=TableStyle([
            ('BACKGROUND', (0,0), (-1,-1), colors.HexColor(BRAND_NAVY)),
            ('TEXTCOLOR', (0,0), (-1,-1), colors.HexColor(BRAND_GOLD)),
            ('FONTNAME', (0,0), (-1,-1), 'Helvetica-Bold'),
            ('ALIGN', (0,0), (-1,-1), 'LEFT'),
            ('LEFTPADDING',(0,0),(-1,-1),8), ('RIGHTPADDING',(0,0),(-1,-1),8),
            ('TOPPADDING',(0,0),(-1,-1),6), ('BOTTOMPADDING',(0,0),(-1,-1),6),
            ('BOX',(0,0),(-1,-1), 0.5, colors.HexColor(BRAND_BLUE))
        ]))

    # White Space
    elements.append(box_header("1) White Space Opportunities — where you’re not competing yet"))
    elements.append(Spacer(1, 6))
    ws_tab = [["Category", "Missing SKUs", "Potential Sales (R)"]] + ws_df.to_numpy().tolist()[:12]
    ws_tbl = Table(ws_tab, colWidths=[160, 90, 140])
    ws_tbl.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.lightgrey),
        ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
        ('ALIGN', (1,1), (-1,-1), 'CENTER'),
        ('GRID', (0,0), (-1,-1), 0.25, colors.grey),
    ]))
    elements.append(ws_tbl)
    elements.append(Spacer(1, 8))

    # Stock Turn vs Margin
    elements.append(box_header("2) Stock Turn vs Margin — where to invest vs clear"))
    elements.append(Spacer(1, 6))
    quad_tab = [["Bucket", "SKU Count", "Avg Turn", "Avg Margin %", "Action"]] + quad_summary.to_numpy().tolist()
    quad_tbl = Table(quad_tab, colWidths=[190, 70, 60, 80, 150])
    quad_tbl.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.lightgrey),
        ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
        ('ALIGN', (1,1), (-1,-1), 'CENTER'),
        ('GRID', (0,0), (-1,-1), 0.25, colors.grey),
    ]))
    elements.append(quad_tbl)
    elements.append(Spacer(1, 8))

    # PED
    elements.append(box_header("3) Price Elasticity of Demand — where pricing adds profit"))
    elements.append(Spacer(1, 6))
    if ped_df is not None and not ped_df.empty:
        ped_show = ped_df[["SKU","Elasticity","Current_Price","Recommended_Price","Delta_Revenue","Decision"]].copy()
        ped_show["Elasticity"] = ped_show["Elasticity"].round(2)
        ped_show["Current_Price"] = ped_show["Current_Price"].round(2)
        ped_show["Recommended_Price"] = ped_show["Recommended_Price"].round(2)
        ped_show["Delta_Revenue"] = ped_show["Delta_Revenue"].round(0)
        ped_tab = [["SKU","Elasticity","Current Price","Rec. Price","Δ Revenue (R)","Decision"]] + ped_show.to_numpy().tolist()[:12]
    else:
        ped_tab = [["SKU","Elasticity","Current Price","Rec. Price","Δ Revenue (R)","Decision"],
                   ["—","—","—","—","—","(Insufficient price variation)"]]
    ped_tbl = Table(ped_tab, colWidths=[60, 70, 80, 80, 110, 120])
    ped_tbl.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.lightgrey),
        ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
        ('ALIGN', (1,1), (-2,-1), 'CENTER'),
        ('GRID', (0,0), (-1,-1), 0.25, colors.grey),
    ]))
    elements.append(ped_tbl)
    elements.append(Spacer(1, 8))

    # Supplier
    elements.append(box_header("4) Supplier Risk — reliability & lost sales"))
    elements.append(Spacer(1, 6))
    if sup_df is not None and not sup_df.empty:
        sup_show = sup_df[["Supplier","Reliability_%","Lost_Sales","Risk_Score","Action"]].copy()
        sup_show["Reliability_%"] = sup_show["Reliability_%"].round(0)
        sup_show["Lost_Sales"] = sup_show["Lost_Sales"].round(0)
        sup_show["Risk_Score"] = sup_show["Risk_Score"].round(0)
        sup_tab = [["Supplier","Reliability %","Lost Sales (R)","Risk Score","Action"]] + sup_show.to_numpy().tolist()[:12]
    else:
        sup_tab = [["Supplier","Reliability %","Lost Sales (R)","Risk Score","Action"],
                   ["—","—","—","—","(No supplier file)"]]
    sup_tbl = Table(sup_tab, colWidths=[160, 80, 110, 90, 120])
    sup_tbl.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.lightgrey),
        ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
        ('ALIGN', (1,1), (-2,-1), 'CENTER'),
        ('GRID', (0,0), (-1,-1), 0.25, colors.grey),
    ]))
    elements.append(sup_tbl)
    elements.append(Spacer(1, 8))

    # Actions
    elements.append(box_header("5) Immediate Actions (next 30 days)"))
    elements.append(Spacer(1, 6))
    elements.append(Paragraph(
        "• Add white-space SKUs in top categories.  "
        "• Clear cash-drain SKUs (targeted markdown).  "
        "• Apply recommended price changes on high-confidence SKUs.  "
        "• Initiate dual-sourcing for high-risk suppliers.",
        styles['Small'])
    )

    # ---- Footer callback ----
    footer_text_left = company_name
    footer_parts_right = [company_website, company_email]
    if company_phone:
        footer_parts_right.append(company_phone)
    footer_text_right = "  |  ".join([p for p in footer_parts_right if p])

    def _footer(canvas, doc):
        canvas.saveState()
        # divider
        canvas.setStrokeColorRGB(0.8, 0.8, 0.8)
        canvas.line(32, 28, A4[0]-32, 28)
        # left text
        canvas.setFont("Helvetica", 8)
        canvas.setFillColorRGB(0.15, 0.15, 0.2)
        canvas.drawString(34, 16, footer_text_left)
        # right text
        w = canvas.stringWidth(footer_text_right, "Helvetica", 8)
        canvas.drawString(A4[0]-34-w, 16, footer_text_right)
        # page number center
        page_str = f"Page {doc.page}"
        pw = canvas.stringWidth(page_str, "Helvetica", 8)
        canvas.drawString((A4[0]-pw)/2.0, 16, page_str)
        canvas.restoreState()

    doc.build(elements, onFirstPage=_footer, onLaterPages=_footer)
    pdf_bytes = buffer.getvalue()
    buffer.close()
    return pdf_bytes

# =========================
# Sample Data Generator
# =========================
@st.cache_data
def generate_demo_data(seed=101, n_skus=300):
    rng = np.random.default_rng(seed)

    categories = [
        "Power Tools", "Fasteners", "Paint Accessories", "Electrical", "Plumbing",
        "Garden", "Ladders", "Adhesives", "Safety Gear", "Hand Tools"
    ]
    skus = [f"S{1000+i}" for i in range(n_skus)]
    cat_map = {s: rng.choice(categories) for s in skus}

    base_price = {s: float(rng.uniform(20, 2500)) for s in skus}
    cost_price = {s: round(base_price[s] * float(rng.uniform(0.6, 0.9)), 2) for s in skus}
    units_sold = {s: int(max(0, rng.normal(200, 120))) for s in skus}
    avg_stock = {s: max(1.0, float(rng.normal(30, 15))) for s in skus}

    store_df = pd.DataFrame({
        "SKU": skus,
        "Description": [f"{cat_map[s]} Item {s}" for s in skus],
        "Category": [cat_map[s] for s in skus],
        "Units_Sold": [units_sold[s] for s in skus],
        "Avg_Stock": [round(avg_stock[s], 1) for s in skus],
        "Sell_Price": [round(base_price[s], 2) for s in skus],
        "Cost_Price": [round(cost_price[s], 2) for s in skus],
    })

    # Competitor: overlap + extra SKUs (white space)
    extra_skus = [f"X{9000+i}" for i in range(int(n_skus * 0.2))]
    comp_skus = rng.choice(skus, size=int(n_skus * 0.6), replace=False).tolist() + extra_skus
    comp_df = pd.DataFrame({
        "SKU": comp_skus,
        "Description": [f"{cat_map.get(s, rng.choice(categories))} Item {s}" for s in comp_skus],
        "Category": [cat_map.get(s, rng.choice(categories)) for s in comp_skus],
        "Competitor_Sales": [int(max(0, rng.normal(180, 110))) for _ in comp_skus]
    })

    # Sales history for PED (subset with many price points)
    ped_skus = rng.choice(skus, size=int(n_skus * 0.35), replace=False).tolist()
    records = []
    for s in ped_skus:
        elasticity = float(rng.uniform(-2.5, -0.2))
        p0 = base_price[s]
        for m in range(1, 10):  # 9 months
            p = float(p0 * (1 + rng.uniform(-0.1, 0.1)))
            # demand ~ price^elasticity + noise
            units = np.exp(np.log(max(1.0, 50)) + elasticity * np.log(p / p0)) * (1 + rng.normal(0, 0.15))
            units = max(0.1, units)
            records.append([s, f"2024-{m:02d}-15", float(units), round(p, 2)])
    sales = pd.DataFrame(records, columns=["SKU", "Date", "Units", "Price"])

    # Supplier performance summary
    suppliers = ["ABC Hardware", "XYZ Imports", "LMN Distributors", "QRS Supply", "TUV Industrial"]
    reliability = rng.uniform(55, 98, size=len(suppliers))
    lost_sales = rng.uniform(5000, 120000, size=len(suppliers))
    supplier_summary = pd.DataFrame({
        "Supplier": suppliers,
        "Reliability": reliability.round(1),
        "Lost_Sales": lost_sales.round(0)
    })

    return store_df, comp_df, sales, supplier_summary

# =========================
# Load data (demo or uploads)
# =========================
st.title("")  # keep top clean
header(logo_bytes)

if use_demo:
    store_df, comp_df, sales_demo, supplier_summary = generate_demo_data()
    st.success("✅ Loaded sample demo data.")
    c1, c2, c3, c4 = st.columns(4)
    with c1: st.download_button("Download sample store_data.csv", to_csv_bytes(store_df), "store_data.csv", "text/csv", use_container_width=True)
    with c2: st.download_button("Download sample competitor_data.csv", to_csv_bytes(comp_df), "competitor_data.csv", "text/csv", use_container_width=True)
    with c3: st.download_button("Download sample sales_history.csv", to_csv_bytes(sales_demo), "sales_history.csv", "text/csv", use_container_width=True)
    with c4: st.download_button("Download sample supplier_summary.csv", to_csv_bytes(supplier_summary), "supplier_performance.csv", "text/csv", use_container_width=True)
else:
    if store_file and comp_file:
        store_df = pd.read_csv(store_file)
        comp_df = pd.read_csv(comp_file)
    else:
        store_df = comp_df = None
    sales_demo = pd.read_csv(sales_file) if sales_file is not None else None
    supplier_summary = pd.read_csv(supplier_file) if supplier_file is not None else None

# =========================
# Run analysis
# =========================
if (store_df is not None) and (comp_df is not None):
    # Validate
    if not _df_has_cols(store_df, {"SKU","Description","Category","Units_Sold","Avg_Stock","Sell_Price","Cost_Price"}, "Store Data"):
        st.stop()
    if not _df_has_cols(comp_df, {"SKU","Description","Category","Competitor_Sales"}, "Competitor Data"):
        st.stop()

    # Stock Turn & Margin
    store_df = store_df.copy()
    store_df["Avg_Stock"] = store_df["Avg_Stock"].replace(0, np.nan)
    store_df["Stock_Turn"] = (store_df["Units_Sold"] / store_df["Avg_Stock"]).fillna(0.0)
    store_df["Margin_%"] = ((store_df["Sell_Price"] - store_df["Cost_Price"]) / store_df["Sell_Price"]) \
        .replace([np.inf,-np.inf], np.nan).fillna(0.0) * 100

    store_df["Quadrant"] = store_df.apply(
        lambda r: classify_quadrant(r["Stock_Turn"], r["Margin_%"], turn_threshold, margin_threshold),
        axis=1
    )

    # White Space
    white_space_df = comp_df[~comp_df["SKU"].isin(store_df["SKU"])]
    ws_summary = white_space_df.groupby("Category", as_index=False).agg(
        Missing_SKUs=("SKU","count"),
        Potential_Sales=("Competitor_Sales","sum")
    ).sort_values("Potential_Sales", ascending=False)

    st.subheader("🛒 White Space Opportunities")
    st.dataframe(ws_summary, use_container_width=True, hide_index=True)
    if not ws_summary.empty:
        fig_gap = px.bar(ws_summary.head(30), x="Category", y="Potential_Sales",
                         title="Potential Sales Uplift by Category (Top 30)", text_auto=True)
        st.plotly_chart(fig_gap, use_container_width=True)

    # Stock Turn vs Margin
    st.subheader("📈 Stock Turn vs Margin")
    fig_quad = px.scatter(
        store_df, x="Stock_Turn", y="Margin_%", color="Category",
        hover_data=["SKU","Description","Category","Stock_Turn","Margin_%"],
        title="Stock Turn vs Margin Quadrant"
    )
    fig_quad.add_vline(x=turn_threshold, line_dash="dash", line_color="gray")
    fig_quad.add_hline(y=margin_threshold, line_dash="dash", line_color="gray")
    st.plotly_chart(fig_quad, use_container_width=True)

    st.markdown("**Quadrant Classification**")
    quad_table = store_df[["SKU","Description","Category","Stock_Turn","Margin_%","Quadrant"]].copy()
    st.dataframe(quad_table.sort_values("Quadrant"), use_container_width=True, hide_index=True)

    quad_summary = (store_df
        .assign(Bucket=lambda d: d["Quadrant"])
        .groupby("Bucket", as_index=False)
        .agg(SKU_Count=("SKU","count"),
             Avg_Turn=("Stock_Turn","mean"),
             Avg_Margin=("Margin_%","mean"))
        .assign(Action=lambda d: d["Bucket"].map({
            "⭐ Star":"Increase stock / expand range",
            "⚡ Volume Driver":"Negotiate cost / supplier terms",
            "💎 Niche Profit":"Targeted promo / bundle",
            "🛑 Cash Drain":"Clearance / discontinue"
        }).fillna("—"))
    )
    quad_summary["Avg_Turn"] = quad_summary["Avg_Turn"].round(1)
    quad_summary["Avg_Margin"] = (quad_summary["Avg_Margin"]).round(0).astype(str) + "%"

    # Price Elasticity (PED)
    st.subheader("💰 Price Elasticity (PED) Recommendations")
    ped_results = pd.DataFrame()
    if sales_demo is None:
        st.info("Upload **Sales History** to compute elasticity (SKU, Date, Units, Price), or turn on demo mode.")
    else:
        sales = sales_demo.dropna(subset=["SKU","Units","Price"]).copy()
        sales = sales[(sales["Units"] > 0) & (sales["Price"] > 0)]
        rows = []
        step = price_step_pct / 100.0
        for sku, g in sales.groupby("SKU"):
            price_points = g["Price"].round(2).nunique()
            if price_points < min_price_points:
                continue
            agg = g.groupby("Price", as_index=False)["Units"].mean()
            if len(agg) < 3:
                continue
            lnP = np.log(agg["Price"].values)
            lnQ = np.log(agg["Units"].values)
            if np.std(lnP) == 0:
                continue
            beta, alpha = np.polyfit(lnP, lnQ, 1)  # lnQ = alpha + beta*lnP
            elasticity = float(beta)

            cur_price_series = store_df.loc[store_df["SKU"]==sku, "Sell_Price"]
            cur_price = (cur_price_series.iloc[0] if len(cur_price_series) else float(np.median(agg["Price"].values)))

            def est_units(p): return float(np.exp(alpha) * (p ** elasticity))
            base_rev = cur_price * est_units(cur_price)
            up_price, down_price = cur_price * (1 + step), cur_price * (1 - step)
            up_rev, down_rev = up_price * est_units(up_price), down_price * est_units(down_price)

            if up_rev > max(base_rev, down_rev):
                rec_price, d_rev, decision = up_price, up_rev - base_rev, "Increase price"
            elif down_rev > max(base_rev, up_rev):
                rec_price, d_rev, decision = down_price, down_rev - base_rev, "Discount / Promo"
            else:
                rec_price, d_rev, decision = cur_price, 0.0, "Hold"

            rows.append({
                "SKU": sku,
                "Elasticity": elasticity,
                "Current_Price": float(cur_price),
                "Recommended_Price": float(rec_price),
                "Delta_Revenue": float(d_rev),
                "Decision": decision
            })
        if rows:
            ped_results = pd.DataFrame(rows).sort_values("Delta_Revenue", ascending=False)
            st.dataframe(
                ped_results[["SKU","Elasticity","Current_Price","Recommended_Price","Delta_Revenue","Decision"]],
                use_container_width=True, hide_index=True
            )
        else:
            st.warning("No SKUs had sufficient price variation to estimate elasticity (adjust min price points or use demo).")

    # Supplier Risk
    st.subheader("🚚 Supplier Risk")
    sup_results = pd.DataFrame()
    if (supplier_summary is None) or supplier_summary.empty:
        st.info("Upload **Supplier Performance** file, or use demo mode.")
    else:
        sup = supplier_summary.copy()
        if "Reliability" in sup.columns and "Reliability_%" not in sup.columns:
            sup.rename(columns={"Reliability": "Reliability_%"}, inplace=True)
        if not {"Supplier","Reliability_%","Lost_Sales"}.issubset(sup.columns):
            st.error("Supplier file must have columns: Supplier, Reliability (or Reliability_%), Lost_Sales.")
        else:
            sup["Risk_Score"] = sup["Lost_Sales"] * (1 - (sup["Reliability_%"]/100.0))
            sup["Action"] = np.where(
                sup["Reliability_%"] < 70, "Seek alternative / dual-source",
                np.where(sup["Reliability_%"] < 85, "Negotiate lead times", "Maintain")
            )
            sup_results = sup.sort_values("Risk_Score", ascending=False)
            st.dataframe(sup_results, use_container_width=True, hide_index=True)

    # Downloads
    st.divider()
    c1, c2, c3 = st.columns(3)
    with c1:
        st.download_button("⬇️ White_Space_Opportunities.csv",
                           data=to_csv_bytes(ws_summary), file_name="White_Space_Opportunities.csv",
                           mime="text/csv", use_container_width=True)
    with c2:
        st.download_button("⬇️ Stock_Turn_vs_Margin.csv",
                           data=to_csv_bytes(quad_table), file_name="Stock_Turn_vs_Margin.csv",
                           mime="text/csv", use_container_width=True)
    with c3:
        if not ped_results.empty:
            st.download_button("⬇️ PED_Recommendations.csv",
                               data=to_csv_bytes(ped_results), file_name="PED_Recommendations.csv",
                               mime="text/csv", use_container_width=True)

    # KPIs for PDF
    total_skus = int(store_df["SKU"].nunique())
    ws_skus = int(white_space_df["SKU"].nunique())
    ws_uplift = f"R{int(ws_summary['Potential_Sales'].sum()):,}" if not ws_summary.empty else "R0"
    cash_drains = store_df[store_df["Quadrant"]=="🛑 Cash Drain"].copy()
    cash_release_val = int((cash_drains["Avg_Stock"].fillna(0) * cash_drains["Cost_Price"].fillna(0)).sum()) if not cash_drains.empty else 0
    profit_uplift = int(ped_results["Delta_Revenue"].clip(lower=0).sum()) if not ped_results.empty else 0
    top_supplier = "—"
    if not sup_results.empty:
        worst = sup_results.iloc[0]
        top_supplier = f"{worst['Supplier']} (Risk {int(worst['Risk_Score']):,})"

    kpis = {
        "total_skus": f"{total_skus:,}",
        "ws_skus": f"{ws_skus:,}",
        "ws_uplift": ws_uplift,
        "cash_release": f"R{cash_release_val:,}",
        "profit_uplift": f"R{profit_uplift:,} / yr",
        "top_supplier_risk": top_supplier
    }

    # Build PDF
    pdf_ws = ws_summary.rename(columns={"Potential_Sales":"Potential Sales (R)"})
    if not pdf_ws.empty:
        pdf_ws["Potential Sales (R)"] = pdf_ws["Potential Sales (R)"].round(0).astype(int)
    pdf_for_table = quad_summary.rename(columns={"Avg_Margin":"Avg Margin %","Avg_Turn":"Avg Turn","SKU_Count":"SKU Count"})
    pdf_bytes = build_pdf_bytes(
        kpis,
        pdf_ws[["Category","Missing_SKUs","Potential Sales (R)"]] if not pdf_ws.empty else pd.DataFrame(columns=["Category","Missing_SKUs","Potential Sales (R)"]),
        pdf_for_table[["Bucket","SKU Count","Avg Turn","Avg Margin %","Action"]],
        ped_df=ped_results if not ped_results.empty else None,
        sup_df=sup_results if not sup_results.empty else None,
        logo_bytes=logo_bytes
    )

    st.download_button("🧾 Download Integrated Executive Summary (PDF)",
                       data=pdf_bytes,
                       file_name="Integrated_Executive_Summary.pdf",
                       mime="application/pdf",
                       use_container_width=True)

else:
    st.info("Upload **Store Data** & **Competitor Data**, or turn on **Sample Demo Data** (sidebar).")
