"""
Agile Iteration Reporter (ART/Team Performance Dashboard)

This application analyzes and visualizes Agile Iteration Performance metrics.
It tracks committed vs completed stories across multiple iterations and teams.

Run: streamlit run app_restructured.py
"""

# ============================================================================
# IMPORTS
# ============================================================================

# Standard Library
import io
import traceback
from typing import Dict, Tuple

# Third-Party Libraries
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from dateutil import parser
from PIL import Image
from PyPDF2 import PdfMerger

# ============================================================================
# PAGE CONFIGURATION
# ============================================================================

st.set_page_config(
    page_title="Manage Service Performance Report",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ============================================================================
# CONSTANTS AND THEMES
# ============================================================================

# Theme colors: FedEx + Accenture corporate branding
COLORS = {
    "fedex_purple": "#4D148C",
    "fedex_orange": "#FF6600",
    "accenture_purple": "#A100F2",
    "committed": "#4D148C",      # FedEx Purple
    "completed": "#2ca02c",       # Green
    "pending": "#FF6600",         # FedEx Orange
    "completion_line": "#A100F2"  # Accenture Purple
}

# Performance thresholds for color coding
PERFORMANCE_THRESHOLDS = {
    "excellent": 95,   # >= 95%
    "good": 85,        # >= 85%
    "average": 70,     # >= 70%
    "below_avg": 50,   # >= 50%
    "critical": 0      # < 50%
}

# ============================================================================
# DATA PROCESSING FUNCTIONS
# ============================================================================


def detect_iteration_columns(df: pd.DataFrame) -> Dict[str, Tuple[str, str]]:
    """
    Detect iteration structure and identify Committed/Completed column pairs.

    Supports flexible formats:
    - "Iteration1_Committed" / "Iteration1_Completed"
    - "Iteration 1 Date: Apr 1 – Apr 14: Committed" / "... Completed"
    - Works with any number of iterations (2, 3, 4, +)

    Args:
        df: DataFrame with potential iteration columns

    Returns:
        dict: Mapping of iteration names to (committed_col, completed_col) tuples
              Example: {"Iteration 1": ("col1", "col2"), "Iteration 2": ("col3", "col4")}
    """
    iterations = {}

    # Find columns containing "committed" and "completed"
    committed_cols = [c for c in df.columns if "committed" in c.lower()]
    completed_cols = [c for c in df.columns if "completed" in c.lower()]

    if committed_cols and completed_cols:
        # Strategy 1: Match by date range prefix
        for comm_col in committed_cols:
            for comp_col in completed_cols:
                comm_parts = comm_col.split(":")
                comp_parts = comp_col.split(":")

                # Extract date portion (everything except last part)
                if len(comm_parts) > 1 and len(comp_parts) > 1:
                    comm_date = ":".join(comm_parts[:-1]).strip()
                    comp_date = ":".join(comp_parts[:-1]).strip()

                    if comm_date == comp_date:
                        iter_name = (
                            comm_date
                            if "Iteration" in comm_date
                            else f"Iteration {len(iterations) + 1}"
                        )
                        iterations[iter_name] = (comm_col, comp_col)
                        break

            # Strategy 2: Sequential matching if no date-matched pair found
            if not any(v[0] == comm_col for v in iterations.values()):
                comm_idx = committed_cols.index(comm_col)
                if comm_idx < len(completed_cols):
                    iter_name = f"Iteration {comm_idx + 1}"
                    iterations[iter_name] = (comm_col, completed_cols[comm_idx])

    return iterations


def compute_iteration_aggregated(df: pd.DataFrame) -> Tuple[pd.DataFrame, Dict]:
    """
    Parse and aggregate iteration-based data across all iterations.

    Computes totals for each team/ART combination, summing metrics across
    all detected iterations. Also returns per-iteration breakdowns.

    Args:
        df: Input DataFrame with columns: ART, Team, and iteration pairs

    Returns:
        tuple: (aggregated_df, iteration_breakdown_dict)
            - aggregated_df: DataFrame with summed metrics per team
            - iteration_breakdown_dict: Dict of DataFrames per iteration

    Raises:
        ValueError: If required columns (Team, Committed/Completed pairs) not found
    """
    df_working = df.copy()
    cols_lower = [c.strip().lower() for c in df_working.columns]

    def find_column(names):
        """Helper to find column by multiple name variants (case-insensitive)."""
        for name in names:
            if name in cols_lower:
                return df_working.columns[cols_lower.index(name)]
        return None

    # Detect ART and Team columns
    art_col = find_column(["art", "art name", "art_name", "release train", "train"])
    team_col = find_column(["team", "teams", "team name", "team_name"])

    if not team_col:
        raise ValueError(
            f"Could not detect 'Team' column. Available: {list(df_working.columns)}"
        )

    # Detect iteration columns
    iterations = detect_iteration_columns(df_working)
    if not iterations:
        raise ValueError(
            f"Could not detect iteration columns (Committed/Completed pairs). "
            f"Available: {list(df_working.columns)}"
        )

    # Aggregate across all iterations
    agg_data = []
    for idx, row in df_working.iterrows():
        team = str(row[team_col]).strip() if team_col else f"Team {idx}"
        art = str(row[art_col]).strip() if art_col else "General"

        total_committed = 0
        total_completed = 0

        for iter_name, (committed_col, completed_col) in iterations.items():
            try:
                committed_val = pd.to_numeric(row[committed_col], errors="coerce")
                completed_val = pd.to_numeric(row[completed_col], errors="coerce")

                committed = int(committed_val) if pd.notna(committed_val) else 0
                completed = int(completed_val) if pd.notna(completed_val) else 0

                total_committed += committed
                total_completed += completed
            except Exception:
                pass  # Silently skip conversion errors

        completion_pct = (
            (total_completed / total_committed * 100)
            if total_committed > 0
            else 0.0
        )

        agg_data.append({
            "ART": art,
            "Team": team,
            "Committed": total_committed,
            "Completed": total_completed,
            "Pending": max(0, total_committed - total_completed),
            "CompletionPct": completion_pct,
        })

    agg_df = pd.DataFrame(agg_data)

    # Build per-iteration breakdown
    iteration_breakdown = {}
    for iter_name, (committed_col, completed_col) in iterations.items():
        iter_data = []
        for idx, row in df_working.iterrows():
            team = str(row[team_col]).strip() if team_col else f"Team {idx}"
            art = str(row[art_col]).strip() if art_col else "General"
            try:
                committed_val = pd.to_numeric(row[committed_col], errors="coerce")
                completed_val = pd.to_numeric(row[completed_col], errors="coerce")

                committed = int(committed_val) if pd.notna(committed_val) else 0
                completed = int(completed_val) if pd.notna(completed_val) else 0

                pct = (completed / committed * 100) if committed > 0 else 0.0
                iter_data.append({
                    "Team": team,
                    "ART": art,
                    "Committed": committed,
                    "Completed": completed,
                    "Pending": max(0, committed - completed),
                    "CompletionPct": pct,
                })
            except Exception:
                pass  # Silently skip rows with conversion errors

        iteration_breakdown[iter_name] = pd.DataFrame(iter_data)

    return agg_df, iteration_breakdown

# ============================================================================
# UTILITY FUNCTIONS - PERFORMANCE COLORS
# ============================================================================


def get_performance_color(completion_pct: float) -> str:
    """
    Map completion percentage to a color based on performance thresholds.

    Args:
        completion_pct: Completion percentage (0-100)

    Returns:
        Hex color code for the performance tier
    """
    if completion_pct >= PERFORMANCE_THRESHOLDS["excellent"]:
        return "#2ca02c"  # Dark Green - Excellent
    elif completion_pct >= PERFORMANCE_THRESHOLDS["good"]:
        return "#66bb6a"  # Light Green - Good
    elif completion_pct >= PERFORMANCE_THRESHOLDS["average"]:
        return "#ffca28"  # Amber - Average
    elif completion_pct >= PERFORMANCE_THRESHOLDS["below_avg"]:
        return "#ff9800"  # Orange - Below Average
    else:
        return "#f44336"  # Red - Critical

# ============================================================================
# VISUALIZATION FUNCTIONS - FIGURE BUILDERS
# ============================================================================


def build_committed_vs_completed_fig(agg: pd.DataFrame, title: str) -> go.Figure:
    """
    Build stacked bar chart: Completed + Pending = Committed stories by team.

    Args:
        agg: Aggregated DataFrame with Team, Committed, Completed, Pending columns
        title: Chart title

    Returns:
        Plotly figure object
    """
    fig = go.Figure()

    # Completed (completed stories)
    fig.add_trace(go.Bar(
        x=agg["Team"],
        y=agg["Completed"],
        name="Completed",
        marker_color=COLORS["completed"],
        text=agg["Completed"],
        textposition="inside",
        hovertemplate="%{x}<br>Completed: %{y}<extra></extra>"
    ))

    # Pending (uncommitted stories)
    fig.add_trace(go.Bar(
        x=agg["Team"],
        y=agg["Pending"],
        name="Pending",
        marker_color=COLORS["pending"],
        text=agg["Pending"],
        textposition="inside",
        hovertemplate="%{x}<br>Pending: %{y}<extra></extra>"
    ))

    fig.update_layout(
        barmode="stack",
        title=dict(
            text=title,
            font=dict(size=16, color=COLORS["fedex_purple"], family="Arial Black")
        ),
        xaxis_title="Team",
        yaxis_title="Stories",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        template="plotly_white",
        margin=dict(t=120, b=40, l=60, r=20),
        height=550,
        plot_bgcolor="rgba(245,245,245,1)",
        paper_bgcolor="white"
    )

    # Add completion % display above bars
    for i, row in agg.iterrows():
        total = row["Committed"]
        pct = f"{row['CompletionPct']:.1f}%"

        fig.add_annotation(
            x=row["Team"],
            y=total + (total * 0.15),  # 15% above the bar top
            text=pct,
            showarrow=False,
            font=dict(
                size=13,
                color=COLORS["fedex_purple"],
                family="Arial Black"
            ),
            bgcolor="rgba(255, 255, 255, 0.8)",
            bordercolor=COLORS["fedex_purple"],
            borderwidth=2,
            borderpad=4
        )

    return fig


def build_completion_percentage_fig(agg: pd.DataFrame, title: str) -> go.Figure:
    """
    Build horizontal bar chart showing ART Completion % performance.

    Groups by Agile Release Train and provides leadership-level visibility.

    Args:
        agg: Aggregated DataFrame
        title: Chart title

    Returns:
        Plotly figure object
    """
    # Group by ART and aggregate
    art_agg = agg.groupby("ART").agg({
        "Committed": "sum",
        "Completed": "sum",
        "Pending": "sum"
    }).reset_index()
    art_agg["CompletionPct"] = (
        (art_agg["Completed"] / art_agg["Committed"] * 100).fillna(0)
    )

    # Sort by completion percentage ascending
    art_agg_sorted = art_agg.sort_values("CompletionPct", ascending=True)

    # Color code by performance tier
    colors = [get_performance_color(pct) for pct in art_agg_sorted["CompletionPct"]]

    fig = go.Figure()

    # Horizontal bar chart
    fig.add_trace(go.Bar(
        y=art_agg_sorted["ART"],
        x=art_agg_sorted["CompletionPct"],
        orientation="h",
        marker=dict(
            color=colors,
            line=dict(width=2, color="white")
        ),
        text=[f"{v:.1f}%" for v in art_agg_sorted["CompletionPct"]],
        textposition="outside",
        hovertemplate=(
            "<b>%{y}</b><br>Completion: %{x:.1f}%<br>"
            "Committed: %{customdata0}<br>Completed: %{customdata1}<br>"
            "Pending: %{customdata2}<extra></extra>"
        ),
        customdata=art_agg_sorted[["Committed", "Completed", "Pending"]].values,
        name="Completion %"
    ))

    # Add 85% threshold line (good performance)
    fig.add_vline(
        x=85,
        line_dash="dash",
        line_color="orange",
        line_width=2,
        annotation_text="85% Target",
        annotation_position="top"
    )

    # Add 100% target line
    fig.add_vline(
        x=100,
        line_dash="solid",
        line_color="green",
        line_width=3,
        annotation_text="100% Ideal",
        annotation_position="top"
    )

    fig.update_layout(
        title=dict(
            text=title,
            font=dict(size=16, color=COLORS["fedex_purple"], family="Arial Black")
        ),
        xaxis_title="Completion %",
        yaxis_title="Agile Release Train (ART)",
        xaxis=dict(range=[0, 110]),
        showlegend=False,
        template="plotly_white",
        margin=dict(t=100, b=60, l=250, r=100),
        height=400,
        hovermode="closest",
        plot_bgcolor="rgba(245,245,245,1)",
        paper_bgcolor="white"
    )

    return fig


def build_by_art_summary_fig(agg: pd.DataFrame, title: str) -> go.Figure:
    """
    Build grouped bar chart showing committed vs completed by ART.

    Args:
        agg: Aggregated DataFrame
        title: Chart title

    Returns:
        Plotly figure object
    """
    # Group by ART
    art_summary = agg.groupby("ART").agg({
        "Committed": "sum",
        "Completed": "sum",
        "Pending": "sum"
    }).reset_index()
    art_summary["CompletionPct"] = (
        (art_summary["Completed"] / art_summary["Committed"] * 100).fillna(0)
    )

    fig = go.Figure()

    fig.add_trace(go.Bar(
        x=art_summary["ART"],
        y=art_summary["Committed"],
        name="Committed",
        marker_color=COLORS["committed"],
        text=art_summary["Committed"],
        textposition="outside"
    ))

    fig.add_trace(go.Bar(
        x=art_summary["ART"],
        y=art_summary["Completed"],
        name="Completed",
        marker_color=COLORS["completed"],
        text=art_summary["Completed"],
        textposition="outside"
    ))

    fig.update_layout(
        title=dict(
            text=title,
            font=dict(size=16, color=COLORS["fedex_purple"], family="Arial Black")
        ),
        xaxis_title="ART (Agile Release Train)",
        yaxis_title="Stories",
        barmode="group",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        template="plotly_white",
        margin=dict(t=120, b=40, l=60, r=20),
        height=550,
        plot_bgcolor="rgba(245,245,245,1)",
        paper_bgcolor="white"
    )

    # Add completion % above each ART group
    for i, row in art_summary.iterrows():
        committed = row["Committed"]
        pct = f"{row['CompletionPct']:.1f}%"

        fig.add_annotation(
            x=row["ART"],
            y=committed + (committed * 0.1),  # 10% above the committed bar
            text=pct,
            showarrow=False,
            font=dict(
                size=12,
                color=COLORS["fedex_purple"],
                family="Arial Black"
            ),
            bgcolor="rgba(255, 255, 255, 0.8)",
            bordercolor=COLORS["fedex_purple"],
            borderwidth=2,
            borderpad=4
        )

    return fig

# ============================================================================
# EXPORT UTILITIES
# ============================================================================


def fig_to_image_bytes(fig: go.Figure, format_type: str = "png", scale: int = 2):
    """
    Export Plotly figure to image bytes.

    Args:
        fig: Plotly figure object
        format_type: Image format ("png", "jpeg", etc.)
        scale: Image scale factor

    Returns:
        Image bytes or None if export failed
    """
    try:
        return fig.to_image(format=format_type, width=1400, height=700, scale=scale)
    except Exception:
        return None


def png_bytes_to_pdf_bytes(png_bytes: bytes) -> bytes:
    """
    Convert PNG bytes to single-page PDF bytes using PIL.

    Args:
        png_bytes: Image bytes in PNG format

    Returns:
        PDF bytes
    """
    img = Image.open(io.BytesIO(png_bytes)).convert("RGB")
    pdf_io = io.BytesIO()
    img.save(pdf_io, format="PDF", resolution=300)
    pdf_io.seek(0)
    return pdf_io.read()


def merge_pdf_bytes(list_of_pdf_bytes: list) -> bytes:
    """
    Merge multiple PDF byte blobs into a single PDF.

    Args:
        list_of_pdf_bytes: List of PDF byte objects

    Returns:
        Merged PDF bytes
    """
    merger = PdfMerger()
    for b in list_of_pdf_bytes:
        merger.append(io.BytesIO(b))
    out_io = io.BytesIO()
    merger.write(out_io)
    merger.close()
    out_io.seek(0)
    return out_io.read()

# ============================================================================
# UI: PAGE HEADER
# ============================================================================

st.title("ART/Team Iteration Performance - Committed vs Completed Stories")
st.markdown(
    "**📊 Supports Multiple Iterations** — Upload data for 2, 3, 4, or more "
    "iterations and compare performance across iterations"
)

# ============================================================================
# UI: FILE UPLOAD
# ============================================================================

uploaded = st.file_uploader(
    "📊 Upload Excel/CSV - Format: ART | Team | Iteration 1 Committed/Completed | "
    "Iteration 2 Committed/Completed | [Iteration 3+, Optional]",
    type=["csv", "xlsx", "xls"]
)

# Download sample template
try:
    sample_file_path = "PnD Master Tracker .xlsx"
    with open(sample_file_path, "rb") as sample_file:
        sample_bytes = sample_file.read()
    st.download_button(
        label="💾 Download Sample Excel Template",
        data=sample_bytes,
        file_name="sample_iteration_data.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        help="Download template, fill in team data, and upload back to generate graphs"
    )
except FileNotFoundError:
    st.warning("⚠️ Sample template not found in project folder.")

# ============================================================================
# DATA LOADING AND PROCESSING
# ============================================================================

# Initialize variables
iteration_breakdown = {}
agg = pd.DataFrame()

if uploaded:
    try:
        # Load file
        if uploaded.name.lower().endswith((".xls", ".xlsx")):
            raw_df = pd.read_excel(uploaded, sheet_name=0, engine="openpyxl")
        else:
            raw_df = pd.read_csv(uploaded)

        # Process data
        agg, iteration_breakdown = compute_iteration_aggregated(raw_df)

        # Extract iteration names
        iteration_names = list(iteration_breakdown.keys())
        st.success("✅ File loaded successfully!")

        # Show summary metrics
        col_iter1, col_iter2, col_iter3 = st.columns(3)
        with col_iter1:
            st.metric("📊 Iterations Detected", len(iteration_breakdown))
        with col_iter2:
            st.metric("👥 Teams Found", len(agg))
        with col_iter3:
            st.metric("📈 Total Stories (All Iterations)", int(agg["Committed"].sum()))

    except Exception as e:
        st.error(f"❌ Error: {str(e)}")
        st.info("**Debug Info - File Structure:**")
        try:
            if uploaded.name.lower().endswith((".xls", ".xlsx")):
                df_preview = pd.read_excel(uploaded, sheet_name=0, engine="openpyxl")
            else:
                df_preview = pd.read_csv(uploaded)
            st.write("**Columns found:**")
            st.write(", ".join(list(df_preview.columns)))
            st.write("**First row (preview):**")
            preview_cols = [
                c for c in df_preview.columns
                if not any(x in c.lower() for x in ["date", "range", "period"])
            ][:5]
            if preview_cols:
                st.write(df_preview[preview_cols].head(3).to_dict())
        except Exception as debug_e:
            st.write(f"Could not display debug info: {debug_e}")

        st.info("""
        **Expected Format:**
        - Column "ART" (Agile Release Train name)
        - Column "Teams" or "Team"
        - Column "Iteration1_Committed" - Stories committed in iteration 1
        - Column "Iteration1_Completed" - Stories completed in iteration 1
        - Column "Iteration2_Committed" - Stories committed in iteration 2
        - Column "Iteration2_Completed" - Stories completed in iteration 2
        """)
        st.stop()
else:
    st.info("📁 Upload a file to proceed.")
    st.stop()

# ============================================================================
# UI: SIDEBAR CONTROLS
# ============================================================================

st.sidebar.header("Display & Export Options")
order_by = st.sidebar.selectbox(
    "Order teams by",
    options=["Team (A→Z)", "Completion % (desc)", "Committed (desc)"],
    index=0
)
highlight_threshold = st.sidebar.slider(
    "⚠️ Highlight teams with Completion % below",
    min_value=0,
    max_value=100,
    value=75
)

# Add info message in sidebar
st.sidebar.markdown("---")
st.sidebar.info(
    "**Customize Your View:** Use the options above to adjust ordering and "
    "completion threshold to focus on key areas."
)

# Apply ordering
if order_by == "Completion % (desc)":
    agg = agg.sort_values("CompletionPct", ascending=False).reset_index(drop=True)
elif order_by == "Committed (desc)":
    agg = agg.sort_values("Committed", ascending=False).reset_index(drop=True)
else:
    agg = agg.sort_values("Team").reset_index(drop=True)

# ============================================================================
# UI: MAIN CONTENT - SUMMARY METRICS
# ============================================================================

iteration_display = " | ".join(iteration_names)
st.markdown(
    f"<h2 style='color: #4D148C;'>📊 Iteration Summary "
    f"<span style='background-color: #A100F2; color: white; padding: 8px 12px; "
    f"border-radius: 6px; font-weight: bold; font-size: 0.50em;'>[{iteration_display}]</span></h2>",
    unsafe_allow_html=True
)

total_committed = int(agg["Committed"].sum())
total_completed = int(agg["Completed"].sum())
total_pending = int(agg["Pending"].sum())
overall_pct = (total_completed / total_committed * 100) if total_committed else 0.0

col_m1, col_m2, col_m3 = st.columns(3)
with col_m1:
    st.metric("Committed", f"{total_committed}")
with col_m2:
    st.metric("Completed", f"{total_completed}")
with col_m3:
    st.metric("Completion %", f"{overall_pct:.1f}%")

st.markdown("---")

# ============================================================================
# UI: MAIN CONTENT - TEAM BREAKDOWN TABLE
# ============================================================================

st.markdown("<h2 style='color: #4D148C;'>📈 Team Breakdown</h2>", unsafe_allow_html=True)
display = agg.copy()
display["CompletionPctStr"] = display["CompletionPct"].map(lambda v: f"{v:.1f}%")

display_grouped = display[
    ["ART", "Team", "Committed", "Completed", "Pending", "CompletionPctStr"]
].copy()
display_grouped = display_grouped.sort_values(["ART", "Team"]).reset_index(drop=True)
display_grouped.columns = ["ART", "Team", "Committed", "Completed", "Pending", "Completion %"]

st.dataframe(
    display_grouped,
    use_container_width=True,
    hide_index=True
)

st.markdown("---")

# ============================================================================
# UI: MAIN CONTENT - CHARTS
# ============================================================================

st.markdown("<h2 style='color: #4D148C;'>📉 Charts</h2>", unsafe_allow_html=True)

# Chart 1: Committed vs Completed (Stacked)
fig1 = build_committed_vs_completed_fig(agg, "Committed vs Completed by Team")
st.plotly_chart(fig1, use_container_width=True)

# Highlight underperformers
underperformers = agg[agg["CompletionPct"] < highlight_threshold].sort_values(
    "CompletionPct"
)
if not underperformers.empty:
    with st.expander(f"⚠️ Teams Below {highlight_threshold}% Completion"):
        for _, row in underperformers.iterrows():
            st.warning(
                f"{row['Team']} ({row['ART']}) - {row['CompletionPct']:.1f}% | "
                f"Committed: {row['Committed']}, Completed: {row['Completed']}"
            )

# Chart 2: ART-level summary
fig3 = build_by_art_summary_fig(agg, "Committed vs Completed by ART")
st.plotly_chart(fig3, use_container_width=True)

# ============================================================================
# UI: EXPORTS - PNG AND PDF
# ============================================================================

st.markdown("<h2 style='color: #4D148C;'>Export Reports</h2>", unsafe_allow_html=True)
col1, col2 = st.columns(2)

# Generate figures for export
fig1_export = build_committed_vs_completed_fig(agg, "Committed vs Completed by Team")
fig3_export = build_by_art_summary_fig(agg, "Committed vs Completed by ART")

with col1:
    try:
        png1 = fig_to_image_bytes(fig1_export, format_type="png", scale=2)
        if png1:
            st.download_button(
                "📊 Download Chart 1 (PNG)",
                data=png1,
                file_name="committed_vs_completed.png",
                mime="image/png"
            )
        else:
            st.warning("PNG export requires kaleido.")
    except Exception:
        st.warning("PNG export failed.")

with col2:
    try:
        fig3_png = fig_to_image_bytes(fig3_export, format_type="png", scale=2)
        if fig3_png:
            st.download_button(
                "📈 Download Chart 2 (PNG)",
                data=fig3_png,
                file_name="by_art_summary.png",
                mime="image/png"
            )
        else:
            st.warning("PNG export requires kaleido.")
    except Exception:
        st.warning("PNG export failed.")

# ============================================================================
# UI: PER-ITERATION BREAKDOWN (if multiple iterations)
# ============================================================================

if len(iteration_breakdown) > 1:
    st.markdown("---")
    st.markdown("<h2 style='color: #4D148C;'>📊 Per-Iteration Performance Breakdown</h2>", unsafe_allow_html=True)
    st.markdown(f"**Comparison across {len(iteration_breakdown)} iterations:**")

    try:
        # Create tabs for each iteration
        iteration_tabs = st.tabs(
            [f"📈 {iter_name}" for iter_name in iteration_breakdown.keys()]
        )

        for tab, (iter_name, df_iter) in zip(
            iteration_tabs, iteration_breakdown.items()
        ):
            with tab:
                if df_iter is not None and len(df_iter) > 0:
                    if "Committed" in df_iter.columns and "Completed" in df_iter.columns:
                        iter_committed = int(df_iter["Committed"].sum())
                        iter_completed = int(df_iter["Completed"].sum())
                        iter_pct = (
                            (iter_completed / iter_committed * 100)
                            if iter_committed > 0
                            else 0.0
                        )

                        col_i1, col_i2, col_i3 = st.columns(3)
                        with col_i1:
                            st.metric("Committed", iter_committed)
                        with col_i2:
                            st.metric("Completed", iter_completed)
                        with col_i3:
                            st.metric("Completion %", f"{iter_pct:.1f}%")

                        # Iteration data by ART
                        display_cols = [
                            col for col in
                            ["ART", "Team", "Committed", "Completed", "Pending", "CompletionPct"]
                            if col in df_iter.columns
                        ]
                        st.dataframe(
                            df_iter[display_cols].sort_values(["ART", "Team"]),
                            use_container_width=True,
                            hide_index=True
                        )
                    else:
                        st.warning(
                            f"⚠️ {iter_name}: Missing expected columns "
                            f"(has: {list(df_iter.columns)})"
                        )
                else:
                    st.info(f"No data available for {iter_name}")
    except Exception as e:
        st.warning(f"⚠️ Could not display per-iteration breakdown: {str(e)}")
        st.write(traceback.format_exc())

# ============================================================================
# UI: DATA GROUPED BY ART TABLE
# ============================================================================

st.markdown("<h2 style='color: #4D148C;'>Data Grouped by ART</h2>", unsafe_allow_html=True)
st.markdown(
    "**View all teams organized by their Agile Release Train (ART):**"
)

# Create grouped view
art_groups = agg.groupby("ART", sort=True)

# Display each ART as a section
for art_name, group_df in art_groups:
    with st.expander(f"**{art_name}** ({len(group_df)} teams)", expanded=False):
        # Sort teams within ART
        group_df_sorted = group_df.sort_values("Team").reset_index(drop=True)

        # Create display dataframe
        display_group = group_df_sorted.copy()
        display_group["CompletionPctStr"] = display_group["CompletionPct"].map(
            lambda v: f"{v:.1f}%"
        )

        # Color formatting for completion percentage
        def highlight_low_completion(val):
            if isinstance(val, str) and "%" in val:
                pct = float(val.rstrip("%"))
                if pct < highlight_threshold:
                    return "background-color: #ffe6e6; color: #cc0000; font-weight: bold"
                elif pct >= 95:
                    return "background-color: #e6ffe6; color: #00aa00; font-weight: bold"
            return ""

        # Display table
        display_table = display_group[
            ["Team", "Committed", "Completed", "Pending", "CompletionPctStr"]
        ].copy()
        display_table.columns = [
            "Team", "Committed", "Completed", "Pending", "Completion %"
        ]

        styled_table = display_table.style.map(
            highlight_low_completion, subset=["Completion %"]
        )
        st.dataframe(styled_table, use_container_width=True)

        # ART Summary metrics
        art_committed = group_df_sorted["Committed"].sum()
        art_completed = group_df_sorted["Completed"].sum()
        art_pending = group_df_sorted["Pending"].sum()
        art_completion_pct = (
            (art_completed / art_committed * 100)
            if art_committed > 0
            else 0.0
        )

        col_a1, col_a2, col_a3, col_a4 = st.columns(4)
        with col_a1:
            st.metric("ART Committed", f"{art_committed}")
        with col_a2:
            st.metric("ART Completed", f"{art_completed}")
        with col_a3:
            st.metric("ART Pending", f"{art_pending}")
        with col_a4:
            st.metric("ART Completion %", f"{art_completion_pct:.1f}%")

# ============================================================================
# UI: QUICK INSIGHTS
# ============================================================================

st.markdown("---")
st.markdown("<h2 style='color: #4D148C;'>Quick Insights</h2>", unsafe_allow_html=True)

# Find best and worst performers
best_performer = agg.loc[agg["CompletionPct"].idxmax()]
worst_performer = agg.loc[agg["CompletionPct"].idxmin()]
avg_completion = agg["CompletionPct"].mean()

col_i1, col_i2, col_i3 = st.columns(3)

with col_i1:
    st.info(
        f"✅ **Best Performer**: {best_performer['Team']} "
        f"({best_performer['ART']}) - {best_performer['CompletionPct']:.1f}%"
    )

with col_i2:
    st.warning(
        f"⚠️ **Needs Attention**: {worst_performer['Team']} "
        f"({worst_performer['ART']}) - {worst_performer['CompletionPct']:.1f}%"
    )

with col_i3:
    st.info(f"📊 **Avg Completion**: {avg_completion:.1f}% across all teams")

# Additional statistics
st.write(f"""
**Portfolio Overview:**
- **Total Committed Stories**: {total_committed}
- **Total Completed**: {total_completed}
- **Total Pending**: {total_pending}
- **Overall Completion Rate**: {(total_completed/total_committed*100 if total_committed else 0):.1f}%
- **Number of Teams**: {len(agg)}
- **Number of ARTs**: {agg['ART'].nunique()}
""")


