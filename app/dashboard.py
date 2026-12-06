"""BCBS 239 Executive Control Pack, Basel RWA & Exception Triage Workbench.

Loads strictly precomputed outputs from outputs/ and data/market_fx_feed.csv
for fast, deterministic execution and clean Streamlit Community Cloud deployment.
"""

from __future__ import annotations

import html
import json
import re
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

ROOT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT_DIR / "data"
OUT_DIR = ROOT_DIR / "outputs"

st.set_page_config(
    page_title="BCBS 239 Risk Data Reconciliation & Control Engine",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Institutional FinTech Risk Palette
NAVY = "#0B1F3A"
COBALT = "#1D4ED8"
STEEL = "#3B82F6"
TEAL = "#0D9488"
GREEN = "#15803D"
AMBER = "#D97706"
CRIMSON = "#DC2626"
SLATE = "#64748B"

CUSTOM_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=JetBrains+Mono:wght@500;700&display=swap');

html, body, [class*="css"] {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
}
[data-testid="stDeployButton"] {
    display: none;
}
header[data-testid="stHeader"] {
    background: rgba(241, 245, 249, 0.72);
    backdrop-filter: blur(8px);
}
.block-container {
    padding-top: 2.2rem;
    padding-bottom: 2.5rem;
    max-width: 1460px;
}
[data-testid="stSidebar"] {
    background-color: #FFFFFF;
    border-right: 1px solid #E2E8F0;
}
[data-testid="stVerticalBlockBorderWrapper"] {
    background-color: #FFFFFF;
    border: 1px solid #E2E8F0 !important;
    border-radius: 12px !important;
    box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
    padding: 0.35rem 0.45rem;
}
div[data-testid="stTabs"] [data-baseweb="tab-list"] {
    gap: 8px;
    background: #E2E8F0;
    padding: 5px;
    border-radius: 10px;
    margin-bottom: 14px;
}
div[data-testid="stTabs"] button[role="tab"] {
    border-radius: 7px;
    font-weight: 600;
    font-size: 0.90rem;
    padding: 8px 16px;
    color: #334155;
    border: none !important;
}
div[data-testid="stTabs"] button[role="tab"][aria-selected="true"] {
    background-color: #FFFFFF;
    color: #0B1F3A;
    box-shadow: 0 1px 3px rgba(15, 23, 42, 0.12);
}
.hero-header {
    background: linear-gradient(125deg, #071426 0%, #0F2D52 55%, #1E40AF 100%);
    padding: 22px 26px;
    border-radius: 14px;
    color: #FFFFFF;
    margin-bottom: 14px;
    box-shadow: 0 6px 20px rgba(11, 31, 58, 0.18);
    border: 1px solid rgba(255, 255, 255, 0.08);
}
.hero-kicker {
    font-size: 0.74rem;
    text-transform: uppercase;
    letter-spacing: 0.09em;
    font-weight: 700;
    color: #93C5FD;
    margin-bottom: 4px;
}
.hero-title {
    font-size: 1.55rem;
    font-weight: 800;
    letter-spacing: -0.02em;
    margin: 0;
    color: #FFFFFF;
}
.hero-subtitle {
    font-size: 0.89rem;
    color: #CBD5E1;
    margin-top: 6px;
    line-height: 1.45;
}
.pill-row {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin-top: 12px;
}
.hero-pill {
    background: rgba(255, 255, 255, 0.11);
    border: 1px solid rgba(255, 255, 255, 0.20);
    color: #F8FAFC;
    padding: 4px 11px;
    border-radius: 999px;
    font-size: 0.77rem;
    font-weight: 600;
}
.kpi-card {
    background: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 12px;
    padding: 15px 17px;
    min-height: 128px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    box-shadow: 0 2px 6px rgba(15, 23, 42, 0.04);
    margin-bottom: 12px;
}
.kpi-label {
    font-size: 0.76rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    color: #64748B;
}
.kpi-value {
    font-family: 'JetBrains Mono', 'Inter', monospace;
    font-size: 1.65rem;
    font-weight: 700;
    color: #0F172A;
    margin: 6px 0 6px 0;
    line-height: 1.15;
}
.kpi-footer {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
    font-size: 0.78rem;
    color: #475569;
}
.kpi-badge {
    padding: 2px 8px;
    border-radius: 6px;
    font-weight: 700;
    font-size: 0.73rem;
}
.gate-card {
    background: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 12px;
    padding: 14px 18px;
    margin-bottom: 14px;
    box-shadow: 0 2px 6px rgba(15, 23, 42, 0.04);
}
.sev-bar {
    height: 7px;
    width: 100%;
    border-radius: 999px;
    background: #E2E8F0;
    overflow: hidden;
    display: flex;
    margin-top: 10px;
}
.memo-card {
    background: #F8FAFC;
    border: 1px solid #CBD5E1;
    border-left: 5px solid #0F2D52;
    border-radius: 10px;
    padding: 16px 20px;
    margin-top: 6px;
}
</style>
"""

WORKSTREAMS = [
    {
        "key": "sim_c1_dups",
        "label": "Front Office: Quarantine C1 Duplicates (2h SLA)",
        "help": "Removes 50 P1 duplicate core bookings ($119.43M inflation / $89.57M RWA).",
        "controls": ("BCBS-C1-UNIQUENESS",),
        "owners": None,
    },
    {
        "key": "sim_c2_ratings",
        "label": "Credit Rating Team: Backfill Missing Ratings (4h SLA)",
        "help": "Clears 159 P1 UNRATED_MISSING breaks and releases $48.75M RWA ($3.90M CET1) surcharge.",
        "controls": ("BCBS-C2-COMPLETENESS",),
        "owners": ("Credit Risk Rating Team",),
    },
    {
        "key": "sim_col_legal",
        "label": "Collateral & Legal Ops: Valuations, Pledges & Orphans (4h/24h)",
        "help": "Clears C2 collateral/legal breaks (105 P1, 90 P2) and C5 cross-ledger orphans (27 P1).",
        "controls": ("BCBS-C2-COMPLETENESS", "BCBS-C5-REFERENTIAL"),
        "owners": ("Collateral Operations", "Legal / Collateral Ops", "Reconciliation / Reference Data"),
    },
    {
        "key": "sim_c3_acc",
        "label": "Sub-Ledger Ops: Patch C3 Notional Drift (4h/24h)",
        "help": "Clears 82 P1 and 47 P2 cross-ledger USD variance breaks.",
        "controls": ("BCBS-C3-ACCURACY",),
        "owners": None,
    },
    {
        "key": "sim_c6_ead",
        "label": "Credit Margin Desk: Cure C6 Unsecured Tail (24h SLA)",
        "help": "Resolves 3,031 P2 high-unsecured-tail collateral adequacy exceptions.",
        "controls": ("BCBS-C6-COLLATERAL",),
        "owners": None,
    },
    {
        "key": "sim_c4_fx",
        "label": "Market Data Vendor: Restore EUR/JPY FX SLA (1h SLA)",
        "help": "Restores EUR (13.98h) and JPY (8.98h) feeds within 4.0h SLA, clearing 3,015 P3 breaks.",
        "controls": ("BCBS-C4-TIMELINESS",),
        "owners": None,
    },
]


def _kpi_card(
    col,
    label: str,
    value: str,
    badge: str,
    subtext: str,
    accent: str = NAVY,
    badge_bg: str = "#EFF6FF",
    badge_fg: str = "#1E40AF",
) -> None:
    """Render an equal-height corporate KPI card with zero text truncation."""
    card = (
        f"<div class='kpi-card' style='border-top:3.5px solid {accent};'>"
        f"<div class='kpi-label'>{html.escape(label)}</div>"
        f"<div class='kpi-value'>{html.escape(value)}</div>"
        f"<div class='kpi-footer'>"
        f"<span class='kpi-badge' style='background:{badge_bg};color:{badge_fg};'>{html.escape(badge)}</span>"
        f"<span>{html.escape(subtext)}</span>"
        f"</div></div>"
    )
    col.markdown(card, unsafe_allow_html=True)


def _apply_plotly_style(fig: go.Figure, height: int = 395) -> go.Figure:
    """Apply clean corporate chart styling inside white bordered card containers."""
    fig.update_layout(
        font={"family": "Inter, Segoe UI, sans-serif", "size": 12, "color": "#1E293B"},
        title_font={"size": 14.5, "color": "#0F172A"},
        plot_bgcolor="#FFFFFF",
        paper_bgcolor="#FFFFFF",
        height=height,
        hoverlabel={"bgcolor": "#FFFFFF", "bordercolor": "#CBD5E1", "font_size": 12},
    )
    fig.update_xaxes(showgrid=False, linecolor="#CBD5E1", tickfont={"color": "#475569"})
    fig.update_yaxes(gridcolor="#F1F5F9", zerolinecolor="#CBD5E1", tickfont={"color": "#475569"})
    return fig


@st.cache_data
def load_control_outputs() -> dict:
    """Load precomputed BCBS 239 audit logs, tie-outs, RWA, commentary, and Excel pack."""
    return {
        "tie_out": pd.read_csv(OUT_DIR / "book_tie_out_summary.csv"),
        "summary": pd.read_csv(OUT_DIR / "executive_control_summary.csv"),
        "rwa": pd.read_csv(OUT_DIR / "rwa_control_impact.csv"),
        "exceptions": pd.read_csv(OUT_DIR / "exception_audit_log.csv"),
        "borrowers": pd.read_csv(OUT_DIR / "borrower_break_concentration.csv"),
        "history": pd.read_csv(OUT_DIR / "daily_control_history.csv"),
        "fx_feed": pd.read_csv(DATA_DIR / "market_fx_feed.csv"),
        "attestation": json.loads((OUT_DIR / "attestation_report.json").read_text(encoding="utf-8")),
        "commentary_md": (
            (OUT_DIR / "executive_commentary.md").read_text(encoding="utf-8")
            if (OUT_DIR / "executive_commentary.md").exists()
            else ""
        ),
        "excel_pack_bytes": (
            (OUT_DIR / "BCBS239_Control_Pack.xlsx").read_bytes()
            if (OUT_DIR / "BCBS239_Control_Pack.xlsx").exists()
            else b""
        ),
    }


def _set_preset(mode: str) -> None:
    """Callback for sidebar remediation preset buttons."""
    if mode == "baseline":
        for ws in WORKSTREAMS:
            st.session_state[ws["key"]] = False
    elif mode == "clear_p1":
        for ws in WORKSTREAMS:
            st.session_state[ws["key"]] = ws["key"] in ("sim_c1_dups", "sim_c2_ratings", "sim_col_legal", "sim_c3_acc")
    elif mode == "green":
        for ws in WORKSTREAMS:
            st.session_state[ws["key"]] = True


def compute_simulation_state(data: dict) -> dict:
    """Evaluate active What-If remediation toggles against raw exception rows."""
    exc = data["exceptions"]
    tie = data["tie_out"].iloc[0]
    att = data["attestation"]
    total_unique = int(tie["unique_core_trades"])

    remediated_mask = pd.Series(False, index=exc.index)
    active_labels: list[str] = []
    for ws in WORKSTREAMS:
        if st.session_state.get(ws["key"], False):
            active_labels.append(ws["label"].split(":")[0])
            mask = exc["control_id"].isin(ws["controls"])
            if ws["owners"] is not None:
                mask = mask & exc["root_cause_owner"].isin(ws["owners"])
            remediated_mask = remediated_mask | mask

    rem_exc = exc.loc[~remediated_mask].copy()
    cleared_exc = exc.loc[remediated_mask]

    p1 = int((rem_exc["severity"] == "P1 - CRITICAL").sum())
    p2 = int((rem_exc["severity"] == "P2 - HIGH").sum())
    p3 = int((rem_exc["severity"] == "P3 - MEDIUM").sum())
    gate = (
        "RED - REPORTING BLOCKED"
        if p1 > 0
        else ("AMBER - CONDITIONAL SIGN-OFF" if p2 > 0 or p3 > 0 else "GREEN - ATTESTED")
    )

    core_rem = rem_exc.loc[rem_exc["issue_type"] != "COLLATERAL_ORPHAN_PLEDGE"]
    dq_core = core_rem.loc[
        core_rem["control_id"].isin(
            ["BCBS-C1-UNIQUENESS", "BCBS-C2-COMPLETENESS", "BCBS-C3-ACCURACY", "BCBS-C5-REFERENTIAL"]
        )
    ]
    clean_all = max(0, total_unique - int(core_rem["trade_id"].nunique()))
    dq_clean = max(0, total_unique - int(dq_core["trade_id"].nunique()))
    dq_pass_pct = round(100.0 * dq_clean / max(total_unique, 1), 2)
    full_pass_pct = round(100.0 * clean_all / max(total_unique, 1), 2)

    ratings_cleared = bool(st.session_state.get("sim_c2_ratings", False))
    rwa_surcharge_m = 0.0 if ratings_cleared else float(att["rating_surcharge_rwa_usd"]) / 1e6
    cet1_surcharge_m = 0.0 if ratings_cleared else float(att["rating_surcharge_cet1_usd"]) / 1e6
    rwa_released_m = float(att["rating_surcharge_rwa_usd"]) / 1e6 if ratings_cleared else 0.0
    cet1_released_m = float(att["rating_surcharge_cet1_usd"]) / 1e6 if ratings_cleared else 0.0
    dup_cleared_m = float(tie["duplicate_inflation_usd"]) / 1e6 if st.session_state.get("sim_c1_dups", False) else 0.0

    return {
        "is_simulated": len(active_labels) > 0,
        "active_labels": active_labels,
        "remaining_exc": rem_exc,
        "cleared_count": len(cleared_exc),
        "p1": p1,
        "p2": p2,
        "p3": p3,
        "gate": gate,
        "dq_pass_pct": dq_pass_pct,
        "full_pass_pct": full_pass_pct,
        "dq_clean_trades": dq_clean,
        "clean_core_trades": clean_all,
        "rwa_surcharge_m": rwa_surcharge_m,
        "cet1_surcharge_m": cet1_surcharge_m,
        "rwa_released_m": rwa_released_m,
        "cet1_released_m": cet1_released_m,
        "dup_cleared_m": dup_cleared_m,
    }


def render_sidebar(data: dict, sim: dict) -> bool:
    """Render sidebar Control Tower Scope & Remediation What-If Simulator."""
    att = data["attestation"]
    tie = data["tie_out"].iloc[0]

    with st.sidebar:
        st.markdown("### Control Tower Scope")
        st.caption(
            f"**Batch Cutoff:** `{att['as_of']}`  \n"
            f"**Canonical Trades:** `{int(tie['unique_core_trades']):,}` (`{int(tie['core_raw_rows']):,}` raw)  \n"
            f"**Matched Book:** `{int(tie['matched_trade_count']):,}` trades  \n"
            f"**FX SLA Limit:** `4.0 hours`"
        )
        st.divider()

        st.markdown("### Remediation Simulator")
        st.caption("Simulate workstream sign-off (`RED → AMBER → GREEN`) and CET1 capital release.")

        b1, b2 = st.columns(2)
        b1.button("Baseline", on_click=_set_preset, args=("baseline",), width="stretch")
        b2.button("Clear P1s", on_click=_set_preset, args=("clear_p1",), width="stretch")
        st.button("Full Sign-Off (GREEN)", on_click=_set_preset, args=("green",), width="stretch")

        for ws in WORKSTREAMS:
            st.checkbox(ws["label"], key=ws["key"], help=ws["help"])

        st.divider()
        gate_color = CRIMSON if sim["gate"].startswith("RED") else (AMBER if sim["gate"].startswith("AMBER") else GREEN)
        gate_card = (
            f"<div style='padding:11px 12px;border-radius:8px;border:1px solid #E2E8F0;"
            f"border-left:4px solid {gate_color};background:#F8FAFC;font-size:0.83rem;line-height:1.55;'>"
            f"<div style='font-weight:700;color:{gate_color};margin-bottom:4px;'>{html.escape(sim['gate'])}</div>"
            f"<div>P1: <b>{sim['p1']:,}</b> · P2: <b>{sim['p2']:,}</b> · P3: <b>{sim['p3']:,}</b></div>"
            f"<div>DQ Pass: <b>{sim['dq_pass_pct']:.2f}%</b> · Full: <b>{sim['full_pass_pct']:.2f}%</b></div>"
            f"<div>RWA Freed: <b>${sim['rwa_released_m']:.2f}M</b> (CET1: <b>${sim['cet1_released_m']:.2f}M</b>)</div>"
            f"<div>Dup Quarantined: <b>${sim['dup_cleared_m']:.2f}M</b></div>"
            f"</div>"
        )
        st.markdown(gate_card, unsafe_allow_html=True)

        st.markdown("")
        return st.checkbox(
            "Sync Tab 3 Queue with Simulator",
            value=True,
            help="Hides exceptions cleared in the simulator above from Tab 3.",
        )


def _render_header_and_gate(data: dict, sim: dict) -> None:
    """Render dark navy executive header and live proportional Red/Amber/Green gate strip."""
    att = data["attestation"]
    tie = data["tie_out"].iloc[0]

    hero_html = (
        "<div class='hero-header'>"
        "<div class='hero-kicker'>Global Risk &amp; Compliance · CCAR / FR Y-14Q Control Governance</div>"
        "<div class='hero-title'>BCBS 239 Risk Data Reconciliation &amp; Regulatory Control Workbench</div>"
        "<div class='hero-subtitle'>"
        "Multi-ledger book-to-book tie-out, quarantined duplicate gating, bi-directional orphan detection, "
        "market FX SLA enforcement, and Basel III Standardized RWA / CET1 attribution."
        "</div>"
        "<div class='pill-row'>"
        f"<span class='hero-pill'>Batch Cutoff: {html.escape(str(att['as_of']))}</span>"
        f"<span class='hero-pill'>Canonical Portfolio: {int(tie['unique_core_trades']):,} Trades (${tie['core_dedup_usd'] / 1e9:.2f}B)</span>"
        f"<span class='hero-pill'>Matched Trades: {int(tie['matched_trade_count']):,} ({100.0 * tie['matched_trade_count'] / tie['unique_core_trades']:.2f}%)</span>"
        "<span class='hero-pill'>7-Day Historical Window Tracked</span>"
        "</div></div>"
    )
    st.markdown(hero_html, unsafe_allow_html=True)

    status = sim["gate"]
    if status.startswith("RED"):
        bg, border, fg = "#FEF2F2", CRIMSON, "#991B1B"
    elif status.startswith("AMBER"):
        bg, border, fg = "#FFFBEB", AMBER, "#92400E"
    else:
        bg, border, fg = "#F0FDF4", GREEN, "#166534"

    total_b = max(sim["p1"] + sim["p2"] + sim["p3"], 1)
    w1 = 100.0 * sim["p1"] / total_b
    w2 = 100.0 * sim["p2"] / total_b
    w3 = 100.0 * sim["p3"] / total_b
    sim_tag = " [WHAT-IF SIMULATION]" if sim["is_simulated"] else ""
    bar_html = (
        "<div class='sev-bar' style='background:#DCFCE7;'></div>"
        if (sim["p1"] + sim["p2"] + sim["p3"]) == 0
        else (
            f"<div class='sev-bar'>"
            f"<div style='width:{w1:.2f}%;background:{CRIMSON};' title='P1 Critical: {sim['p1']}'></div>"
            f"<div style='width:{w2:.2f}%;background:{AMBER};' title='P2 High: {sim['p2']}'></div>"
            f"<div style='width:{w3:.2f}%;background:{STEEL};' title='P3 Medium: {sim['p3']}'></div>"
            f"</div>"
        )
    )

    gate_html = (
        f"<div class='gate-card' style='background:{bg};border-left:6px solid {border};'>"
        f"<div style='display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px;'>"
        f"<span style='font-size:15px;font-weight:800;color:{fg};'>Regulatory Reporting Gate{sim_tag}: {html.escape(status)}</span>"
        f"<span style='font-size:12.5px;font-weight:600;color:#334155;'>"
        f"DQ Pass: <b>{sim['dq_pass_pct']:.2f}%</b> &nbsp;|&nbsp; Full Control Pass: <b>{sim['full_pass_pct']:.2f}%</b> &nbsp;|&nbsp; "
        f"Unrated RWA Surcharge: <b>${sim['rwa_surcharge_m']:.2f}M</b>"
        f"</span></div>"
        f"<div style='font-size:13px;color:#1E293B;margin-top:5px;'>"
        f"<span style='color:{CRIMSON};font-weight:700;'>P1 Critical: {sim['p1']:,}</span> &nbsp;·&nbsp; "
        f"<span style='color:{AMBER};font-weight:700;'>P2 High: {sim['p2']:,}</span> &nbsp;·&nbsp; "
        f"<span style='color:{COBALT};font-weight:700;'>P3 Medium: {sim['p3']:,}</span>"
        f"</div>"
        f"{bar_html}"
        f"</div>"
    )
    st.markdown(gate_html, unsafe_allow_html=True)

    if sim["is_simulated"]:
        st.info(
            f"**What-If Remediation Preview Active:** Simulating closure of **{sim['cleared_count']:,}** exceptions across "
            f"**{', '.join(sim['active_labels'])}**. Projected RWA released: **${sim['rwa_released_m']:.2f}M** "
            f"(**${sim['cet1_released_m']:.2f}M** 8% CET1). Click **Baseline** in the sidebar to inspect raw batch state."
        )


def render_tab1_executive(data: dict, sim: dict) -> None:
    """Tab 1: Executive KPI Cards, Card-Wrapped Charts & Formatted Control Tables."""
    tie = data["tie_out"].iloc[0]
    rwa = data["rwa"].copy()
    att = data["attestation"]
    summary = data["summary"].copy()

    net_rwa_b = (float(att["total_reported_rwa_usd"]) / 1e9) - (sim["rwa_released_m"] / 1e3)
    net_cet1_m = (float(att["total_cet1_capital_8pct_usd"]) / 1e6) - sim["cet1_released_m"]

    k1, k2, k3, k4 = st.columns(4)
    _kpi_card(
        k1,
        "Canonical Core Book",
        f"${tie['core_dedup_usd'] / 1e9:.2f}B",
        f"-${tie['duplicate_inflation_usd'] / 1e6:.2f}M Dups",
        f"Quarantined from ${tie['core_raw_usd'] / 1e9:.2f}B raw",
        accent=NAVY,
        badge_bg="#FEF2F2",
        badge_fg="#991B1B",
    )
    _kpi_card(
        k2,
        "Matched Ledger Variance",
        f"${tie['matched_book_variance_usd'] / 1e6:+.2f}M",
        f"{int(tie['core_missing_in_collateral'])} Missing | {int(tie['collateral_only_orphans'])} Orphans",
        f"Across {int(tie['matched_trade_count']):,} matched trades",
        accent=COBALT,
        badge_bg="#EFF6FF",
        badge_fg="#1E40AF",
    )
    _kpi_card(
        k3,
        "Data-Quality Pass (C1–C3, C5)",
        f"{sim['dq_pass_pct']:.2f}%",
        f"Full C1–C6: {sim['full_pass_pct']:.2f}%",
        f"{sim['dq_clean_trades']:,} / {int(tie['unique_core_trades']):,} trades clean",
        accent=TEAL,
        badge_bg="#F0FDFA",
        badge_fg="#115E59",
    )
    _kpi_card(
        k4,
        "Basel III Reported RWA",
        f"${net_rwa_b:.2f}B",
        f"8% CET1: ${net_cet1_m:.2f}M",
        f"Includes ${sim['rwa_surcharge_m']:.2f}M unrated penalty",
        accent=CRIMSON,
        badge_bg="#FEF2F2",
        badge_fg="#991B1B",
    )

    c_left, c_right = st.columns(2)
    with c_left:
        with st.container(border=True):
            wf_labels = [
                "Core Raw<br>(10,050 rows)",
                "C1 Dup<br>Quarantine",
                "Canonical<br>Core Book",
                "C5 Missing<br>Collateral",
                "Matched<br>Core Book",
            ]
            wf_vals = [
                float(tie["core_raw_usd"]) / 1e9,
                -float(tie["duplicate_inflation_usd"]) / 1e9,
                float(tie["core_dedup_usd"]) / 1e9,
                -float(tie["core_missing_in_collateral_usd"]) / 1e9,
                float(tie["matched_core_usd"]) / 1e9,
            ]
            wf_text = [
                f"${wf_vals[0]:.3f}B",
                f"-${abs(wf_vals[1]) * 1e3:.1f}M",
                f"${wf_vals[2]:.3f}B",
                f"-${abs(wf_vals[3]) * 1e3:.1f}M",
                f"${wf_vals[4]:.3f}B",
            ]
            fig_wf = go.Figure(
                go.Waterfall(
                    orientation="v",
                    measure=["absolute", "relative", "total", "relative", "total"],
                    x=wf_labels,
                    y=wf_vals,
                    text=wf_text,
                    textposition="outside",
                    decreasing={"marker": {"color": CRIMSON}},
                    increasing={"marker": {"color": TEAL}},
                    totals={"marker": {"color": NAVY}},
                    connector={"line": {"color": "#94A3B8", "width": 1.2, "dash": "dot"}},
                )
            )
            fig_wf.update_layout(
                title="Book-to-Book Reconciliation Bridge (Zoomed $23.15B–$23.72B)",
                yaxis_title="Exposure ($ Billions USD)",
                yaxis_range=[23.15, 23.72],
                margin={"t": 54, "b": 42, "l": 56, "r": 20},
            )
            fig_wf.add_annotation(
                x=4,
                y=float(tie["matched_core_usd"]) / 1e9 + 0.09,
                text=f"Matched Col: ${float(tie['matched_collateral_usd']) / 1e9:.3f}B<br>Diff: +${float(tie['matched_book_variance_usd']) / 1e6:.2f}M",
                showarrow=False,
                bgcolor="#F8FAFC",
                bordercolor="#CBD5E1",
                borderwidth=1,
                font={"size": 11, "color": "#0F172A"},
            )
            st.plotly_chart(_apply_plotly_style(fig_wf, height=400), width="stretch")

    with c_right:
        with st.container(border=True):
            ctrl_agg = (
                summary.groupby("control_id", as_index=False)
                .agg(
                    breaks=("total_breaks", "sum"),
                    direct_m=("direct_impact_at_risk_usd", lambda s: s.sum() / 1e6),
                    rwa_m=("rwa_impact_usd", lambda s: s.sum() / 1e6),
                )
                .sort_values("rwa_m", ascending=True)
            )
            fig_ctrl = go.Figure()
            fig_ctrl.add_trace(
                go.Bar(
                    y=ctrl_agg["control_id"],
                    x=ctrl_agg["direct_m"],
                    name="Direct Risk ($M)",
                    orientation="h",
                    marker_color=STEEL,
                    text=[f"${v:,.1f}M" for v in ctrl_agg["direct_m"]],
                    textposition="auto",
                )
            )
            fig_ctrl.add_trace(
                go.Bar(
                    y=ctrl_agg["control_id"],
                    x=ctrl_agg["rwa_m"],
                    name="RWA Impact ($M)",
                    orientation="h",
                    marker_color=CRIMSON,
                    text=[f"${v:,.1f}M ({b:,})" for v, b in zip(ctrl_agg["rwa_m"], ctrl_agg["breaks"])],
                    textposition="auto",
                )
            )
            fig_ctrl.update_layout(
                barmode="group",
                title="Direct Risk vs. Incremental RWA by BCBS 239 Control ($M)",
                xaxis_title="USD Impact ($ Millions)",
                legend={"orientation": "h", "yanchor": "top", "y": -0.18, "xanchor": "center", "x": 0.5},
                margin={"t": 52, "b": 68, "l": 155, "r": 24},
            )
            st.plotly_chart(_apply_plotly_style(fig_ctrl, height=405), width="stretch")

    r_left, r_right = st.columns(2)
    with r_left:
        with st.container(border=True):
            fig_rwa = go.Figure()
            fig_rwa.add_trace(
                go.Bar(
                    x=rwa["rating_bucket"],
                    y=rwa["net_unsecured_ead_usd"] / 1e9,
                    name="Net Unsecured EAD ($B)",
                    marker_color=STEEL,
                )
            )
            fig_rwa.add_trace(
                go.Bar(
                    x=rwa["rating_bucket"],
                    y=rwa["total_rwa_usd"] / 1e9,
                    name="Basel III RWA ($B)",
                    marker_color=NAVY,
                )
            )
            unrated_row = rwa.loc[rwa["rating_bucket"] == "UNRATED_MISSING"]
            if not unrated_row.empty:
                u_rwa = float(unrated_row["total_rwa_usd"].iloc[0]) / 1e9
                u_sur = float(unrated_row["rating_surcharge_rwa_usd"].iloc[0]) / 1e6
                fig_rwa.add_annotation(
                    x="UNRATED_MISSING",
                    y=u_rwa,
                    text=f"150% RW Penalty<br>+${u_sur:.2f}M Surcharge",
                    showarrow=True,
                    arrowhead=2,
                    ax=0,
                    ay=-110,
                    bgcolor="#FEF2F2",
                    bordercolor=CRIMSON,
                    font={"size": 10.5, "color": "#991B1B"},
                )
            fig_rwa.update_layout(
                barmode="group",
                title="Haircut-Adjusted Net EAD vs. Basel III RWA by Rating",
                yaxis_title="USD ($ Billions)",
                legend={"orientation": "h", "yanchor": "top", "y": -0.18, "xanchor": "center", "x": 0.5},
                margin={"t": 52, "b": 68, "l": 56, "r": 20},
            )
            st.plotly_chart(_apply_plotly_style(fig_rwa, height=400), width="stretch")

    with r_right:
        with st.container(border=True):
            total_rwa_sum = float(rwa["total_rwa_usd"].sum())
            rwa["rwa_share_pct"] = 100.0 * rwa["total_rwa_usd"] / max(total_rwa_sum, 1.0)
            rwa["rw_pct"] = 100.0 * rwa["basel_risk_weight"]
            fig_rw = make_subplots(specs=[[{"secondary_y": True}]])
            fig_rw.add_trace(
                go.Bar(
                    x=rwa["rating_bucket"],
                    y=rwa["rwa_share_pct"],
                    name="Share of Total RWA (%)",
                    marker_color=COBALT,
                    opacity=0.90,
                    text=[f"{v:.1f}%" for v in rwa["rwa_share_pct"]],
                    textposition="inside",
                    insidetextanchor="middle",
                    textfont={"color": "#FFFFFF", "size": 10.5},
                ),
                secondary_y=False,
            )
            fig_rw.add_trace(
                go.Scatter(
                    x=rwa["rating_bucket"],
                    y=rwa["rw_pct"],
                    mode="lines+markers+text",
                    name="Basel Risk Weight (%)",
                    line={"color": AMBER, "width": 3},
                    marker={"size": 9},
                    text=[f"{int(v)}%" for v in rwa["rw_pct"]],
                    textposition="top center",
                ),
                secondary_y=True,
            )
            fig_rw.update_layout(
                title="Portfolio RWA Concentration & Basel III Risk Weights",
                legend={"orientation": "h", "yanchor": "top", "y": -0.18, "xanchor": "center", "x": 0.5},
                margin={"t": 52, "b": 68, "l": 50, "r": 52},
            )
            fig_rw.update_yaxes(title_text="Share of Total RWA (%)", range=[0, 58], dtick=10, secondary_y=False)
            fig_rw.update_yaxes(
                title_text="Basel Risk Weight (%)",
                range=[-65, 190],
                tickvals=[0, 50, 100, 150],
                secondary_y=True,
            )
            st.plotly_chart(_apply_plotly_style(fig_rw, height=400), width="stretch")

    with st.container(border=True):
        st.markdown("#### Executive BCBS 239 Control Summary (Strictly Separated Impact Definitions)")
        summary_view = summary.copy()
        for src_c, dst_c in (
            ("gross_notional_touched_usd", "gross_m"),
            ("net_unsecured_ead_usd", "net_ead_m"),
            ("direct_impact_at_risk_usd", "direct_m"),
            ("rwa_impact_usd", "rwa_m"),
        ):
            summary_view[dst_c] = (summary_view[src_c] / 1e6).round(2)
        st.dataframe(
            summary_view,
            width="stretch",
            hide_index=True,
            column_order=[
                "control_id",
                "severity",
                "impact_metric_definition",
                "total_breaks",
                "gross_m",
                "net_ead_m",
                "direct_m",
                "rwa_m",
            ],
            column_config={
                "control_id": st.column_config.TextColumn("Control"),
                "severity": st.column_config.TextColumn("Severity"),
                "impact_metric_definition": st.column_config.TextColumn("Impact Definition"),
                "total_breaks": st.column_config.NumberColumn("Breaks", format="%,d"),
                "gross_m": st.column_config.NumberColumn("Gross ($M)", format="$%,.2fM"),
                "net_ead_m": st.column_config.NumberColumn("Net EAD ($M)", format="$%,.2fM"),
                "direct_m": st.column_config.NumberColumn("Direct Risk ($M)", format="$%,.2fM"),
                "rwa_m": st.column_config.NumberColumn("RWA Impact ($M)", format="$%,.2fM"),
            },
        )
        with st.expander("View Basel III Standardized RWA, Benchmark & CET1 Surcharge Breakdown"):
            rwa_view = rwa.drop(columns=["rwa_share_pct"], errors="ignore").copy()
            st.dataframe(
                rwa_view,
                width="stretch",
                hide_index=True,
                column_config={
                    "rating_bucket": st.column_config.TextColumn("Rating Bucket"),
                    "trade_count": st.column_config.NumberColumn("Trades", format="%,d"),
                    "gross_notional_usd": st.column_config.NumberColumn("Gross Notional", format="$%,.2f"),
                    "effective_collateral_usd": st.column_config.NumberColumn("Effective Collateral", format="$%,.2f"),
                    "net_unsecured_ead_usd": st.column_config.NumberColumn("Net Unsecured EAD", format="$%,.2f"),
                    "basel_risk_weight": st.column_config.NumberColumn("Risk Weight", format="%.2f"),
                    "rw_pct": st.column_config.NumberColumn("RW (%)", format="%.0f%%"),
                    "total_rwa_usd": st.column_config.NumberColumn("Total RWA", format="$%,.2f"),
                    "benchmark_rwa_usd": st.column_config.NumberColumn("Benchmark RWA", format="$%,.2f"),
                    "rating_surcharge_rwa_usd": st.column_config.NumberColumn("Unrated Surcharge RWA", format="$%,.2f"),
                    "cet1_capital_8pct_usd": st.column_config.NumberColumn("8% CET1 Capital", format="$%,.2f"),
                },
            )


def render_tab2_trends(data: dict) -> None:
    """Tab 2: 7-Day Run-over-Run Control Trend, FX SLA Monitor, Counterparty Concentration & Commentary."""
    hist = data["history"].copy()
    att = data["attestation"]
    fx = data["fx_feed"].copy()
    as_of_ts = pd.Timestamp(att["as_of"])
    fx["lag_hours"] = ((as_of_ts - pd.to_datetime(fx["feed_timestamp"])).dt.total_seconds() / 3600.0).clip(lower=0.0).round(2)
    fx["sla_status"] = fx["lag_hours"].map(lambda v: "BREACH (>4.0h)" if v > 4.0 else "COMPLIANT")
    breached_fx = int((fx["lag_hours"] > 4.0).sum())

    p1_dod = int(hist["p1_critical"].iloc[-1] - hist["p1_critical"].iloc[-2]) if len(hist) >= 2 else 0
    rwa_dod_m = (float(hist["total_rwa_b"].iloc[-1]) - float(hist["total_rwa_b"].iloc[-2])) * 1e3 if len(hist) >= 2 else 0.0

    t1, t2, t3, t4 = st.columns(4)
    _kpi_card(
        t1,
        "7-Day Avg DQ Pass Rate",
        f"{hist['dq_pass_rate_pct'].mean():.2f}%",
        f"Latest: {hist['dq_pass_rate_pct'].iloc[-1]:.2f}%",
        f"Min {hist['dq_pass_rate_pct'].min():.2f}% – Max {hist['dq_pass_rate_pct'].max():.2f}%",
        accent=TEAL,
        badge_bg="#F0FDFA",
        badge_fg="#115E59",
    )
    _kpi_card(
        t2,
        "Latest P1 Critical Breaks",
        f"{int(hist['p1_critical'].iloc[-1]):,}",
        f"{p1_dod:+d} DoD",
        f"vs {hist['batch_date'].iloc[-2] if len(hist) >= 2 else 'prior'}",
        accent=CRIMSON,
        badge_bg="#FEF2F2",
        badge_fg="#991B1B",
    )
    _kpi_card(
        t3,
        "DoD Basel III RWA Move",
        f"${hist['total_rwa_b'].iloc[-1]:.2f}B",
        f"{'+' if rwa_dod_m >= 0 else '-'}${abs(rwa_dod_m):.2f}M DoD",
        f"Unrated surcharge: ${hist['rating_surcharge_rwa_m'].iloc[-1]:.2f}M",
        accent=NAVY,
        badge_bg="#EFF6FF",
        badge_fg="#1E40AF",
    )
    _kpi_card(
        t4,
        "FX Feeds Breaching 4h SLA",
        f"{breached_fx} / {len(fx)}",
        f"Max {fx['lag_hours'].max():.2f}h ({fx.loc[fx['lag_hours'].idxmax(), 'currency']})",
        "EUR & JPY exceed 4.0h batch cutoff",
        accent=AMBER,
        badge_bg="#FFFBEB",
        badge_fg="#92400E",
    )

    with st.container(border=True):
        view_mode = st.radio(
            "Run-over-Run Trend Perspective",
            ["Control Breaks & DQ Pass Rate", "Basel III RWA (USD Bn) & Unrated Surcharge (USD Mn)"],
            horizontal=True,
        )
        fig_hist = make_subplots(specs=[[{"secondary_y": True}]])
        if view_mode == "Control Breaks & DQ Pass Rate":
            fig_hist.add_trace(
                go.Bar(
                    x=hist["batch_date"],
                    y=hist["p1_critical"],
                    name="P1 Critical Breaks",
                    marker_color=CRIMSON,
                    opacity=0.88,
                    text=hist["p1_critical"],
                    textposition="outside",
                ),
                secondary_y=False,
            )
            fig_hist.add_trace(
                go.Scatter(
                    x=hist["batch_date"],
                    y=hist["dq_pass_rate_pct"],
                    mode="lines+markers+text",
                    name="DQ Pass Rate (%)",
                    line={"color": TEAL, "width": 3},
                    marker={"size": 8},
                    text=[f"{v:.2f}%" for v in hist["dq_pass_rate_pct"]],
                    textposition="top center",
                ),
                secondary_y=True,
            )
            fig_hist.update_layout(
                title="7-Day Control Batch Trajectory (10,000 Trades/Day): P1 Breaks vs. DQ Pass Rate",
                hovermode="x unified",
                legend={"orientation": "h", "yanchor": "top", "y": -0.18, "xanchor": "center", "x": 0.5},
                margin={"t": 52, "b": 68, "l": 50, "r": 50},
            )
            fig_hist.update_yaxes(title_text="P1 Critical Count", range=[0, max(hist["p1_critical"]) * 1.25], secondary_y=False)
            fig_hist.update_yaxes(title_text="DQ Pass Rate (%)", range=[92, 97], secondary_y=True)
        else:
            fig_hist.add_trace(
                go.Bar(
                    x=hist["batch_date"],
                    y=hist["rating_surcharge_rwa_m"],
                    name="Unrated RWA Surcharge ($M)",
                    marker_color=AMBER,
                    opacity=0.88,
                    text=[f"${v:.1f}M" for v in hist["rating_surcharge_rwa_m"]],
                    textposition="outside",
                ),
                secondary_y=False,
            )
            fig_hist.add_trace(
                go.Scatter(
                    x=hist["batch_date"],
                    y=hist["total_rwa_b"],
                    mode="lines+markers+text",
                    name="Total Basel III RWA ($B)",
                    line={"color": NAVY, "width": 3},
                    marker={"size": 8},
                    text=[f"${v:.2f}B" for v in hist["total_rwa_b"]],
                    textposition="top center",
                ),
                secondary_y=True,
            )
            fig_hist.update_layout(
                title="7-Day Basel III Capital Sensitivity: Unrated Surcharge ($M) vs. Total RWA ($B)",
                hovermode="x unified",
                legend={"orientation": "h", "yanchor": "top", "y": -0.18, "xanchor": "center", "x": 0.5},
                margin={"t": 52, "b": 68, "l": 50, "r": 50},
            )
            fig_hist.update_yaxes(title_text="Unrated Surcharge ($M)", range=[0, max(hist["rating_surcharge_rwa_m"]) * 1.28], secondary_y=False)
            fig_hist.update_yaxes(title_text="Total Portfolio RWA ($B)", range=[2.70, 2.90], secondary_y=True)

        st.plotly_chart(_apply_plotly_style(fig_hist, height=400), width="stretch")

    c1, c2 = st.columns(2)
    with c1:
        with st.container(border=True):
            fx_plot = fx.sort_values("lag_hours", ascending=True).copy()
            fx_plot["shock_pct_lbl"] = (fx_plot["fx_3sigma_shock_pct"] * 100.0).map(lambda v: f"{v:.1f}%")
            fig_fx = px.bar(
                fx_plot,
                x="lag_hours",
                y="currency",
                orientation="h",
                color="sla_status",
                color_discrete_map={"BREACH (>4.0h)": CRIMSON, "COMPLIANT": TEAL},
                text=fx_plot["lag_hours"].map(lambda h: f"{h:.2f}h"),
                title="Market FX Feed SLA Latency vs. 4.0h Cutoff",
                labels={"lag_hours": "Feed Latency (Hours)", "currency": "Currency", "sla_status": "SLA Status"},
                hover_data=["shock_pct_lbl", "fx_rate_to_usd", "feed_timestamp"],
            )
            fig_fx.add_vline(
                x=4.0,
                line_dash="dash",
                line_color="#0F172A",
                annotation_text="4.0h SLA Limit",
                annotation_position="bottom right",
            )
            fig_fx.update_traces(textposition="outside")
            fig_fx.update_layout(
                xaxis_range=[0, max(fx_plot["lag_hours"].max() * 1.22, 6.0)],
                showlegend=False,
                margin={"t": 52, "b": 42, "l": 55, "r": 24},
            )
            st.plotly_chart(_apply_plotly_style(fig_fx, height=380), width="stretch")

    with c2:
        with st.container(border=True):
            bor = data["borrowers"].head(12).sort_values("rwa_impact_usd", ascending=True).copy()
            fig_bor = px.bar(
                bor,
                x=bor["rwa_impact_usd"] / 1e6,
                y="borrower_id",
                orientation="h",
                color="p1_breaks",
                color_continuous_scale=["#F59E0B", "#DC2626", "#7F1D1D"],
                text=[f"${v/1e6:.2f}M ({b})" for v, b in zip(bor["rwa_impact_usd"], bor["total_breaks"])],
                title="Top 12 Counterparties by Break RWA Impact ($M)",
                labels={"x": "RWA Impact ($M USD)", "borrower_id": "Borrower", "p1_breaks": "P1"},
                hover_data=["unique_trades", "gross_notional_usd"],
            )
            fig_bor.update_traces(textposition="outside")
            fig_bor.update_layout(
                xaxis_range=[0, (bor["rwa_impact_usd"].max() / 1e6) * 1.50],
                margin={"t": 52, "b": 42, "l": 80, "r": 32},
            )
            st.plotly_chart(_apply_plotly_style(fig_bor, height=380), width="stretch")

    with st.container(border=True):
        st.markdown("#### Root-Cause Owner SLA Escalation Queue")
        owner_df = pd.DataFrame(att["owner_escalation_queue"])
        st.dataframe(
            owner_df,
            width="stretch",
            hide_index=True,
            column_config={
                "root_cause_owner": st.column_config.TextColumn("Root-Cause Owner"),
                "severity": st.column_config.TextColumn("Severity"),
                "breaks": st.column_config.NumberColumn("Breaks", format="%,d"),
                "sla_hours": st.column_config.NumberColumn("SLA", format="%d hrs"),
                "rwa_impact_usd": st.column_config.NumberColumn("RWA Impact", format="$%,.2f"),
            },
        )
        with st.expander("View Full Top-20 Counterparty Break Concentration"):
            st.dataframe(
                data["borrowers"],
                width="stretch",
                hide_index=True,
                column_config={
                    "borrower_id": st.column_config.TextColumn("Borrower ID"),
                    "total_breaks": st.column_config.NumberColumn("Total Breaks", format="%,d"),
                    "unique_trades": st.column_config.NumberColumn("Unique Trades", format="%,d"),
                    "p1_breaks": st.column_config.NumberColumn("P1 Breaks", format="%,d"),
                    "gross_notional_usd": st.column_config.NumberColumn("Gross Notional", format="$%,.2f"),
                    "rwa_impact_usd": st.column_config.NumberColumn("RWA Impact", format="$%,.2f"),
                },
            )

    if data.get("commentary_md"):
        with st.container(border=True):
            st.markdown("#### Stakeholder Risk Control Committee Briefing (Auto-Drafted DoD Memo)")
            body_md = re.sub(r"^#\s+.*?\n+", "", data["commentary_md"].strip())
            body_md = re.sub(r"^##\s+", "##### ", body_md, flags=re.MULTILINE)
            body_md = re.sub(r"`([^`]+)`", r"\1", body_md)
            safe_md = body_md.replace("$", "\\$")
            st.markdown(safe_md)


def render_tab3_triage(data: dict, sim: dict, apply_sim_to_triage: bool) -> None:
    """Tab 3: Interactive Exception Audit Queue, Issue Breakdown & Multi-Format Export."""
    att = data["attestation"]
    exc = (sim["remaining_exc"] if (apply_sim_to_triage and sim["is_simulated"]) else data["exceptions"]).copy()

    with st.container(border=True):
        st.markdown("#### Exception Filter & Drill-Down Bar")
        if apply_sim_to_triage and sim["is_simulated"]:
            st.caption(f"Showing **{len(exc):,}** unresolved breaks remaining after sidebar simulator toggles.")
        elif exc.empty:
            st.success("All exception breaks remediated in the current simulation! Reporting gate is GREEN.")
            return

        f1, f2, f3, f4, f5 = st.columns([1.2, 1.0, 1.3, 0.8, 1.3])
        sel_ctrl = f1.selectbox("Control ID", ["ALL"] + sorted(exc["control_id"].unique().tolist()))
        sel_sev = f2.selectbox("Severity", ["ALL"] + sorted(exc["severity"].unique().tolist()))
        sel_owner = f3.selectbox("Root-Cause Owner", ["ALL"] + sorted(exc["root_cause_owner"].unique().tolist()))
        sel_ccy = f4.selectbox("Currency", ["ALL"] + sorted(exc["currency"].unique().tolist()))
        search_id = f5.text_input("Search Trade / Borrower / Break ID", value="")

    view = exc
    if sel_ctrl != "ALL":
        view = view.loc[view["control_id"] == sel_ctrl]
    if sel_sev != "ALL":
        view = view.loc[view["severity"] == sel_sev]
    if sel_owner != "ALL":
        view = view.loc[view["root_cause_owner"] == sel_owner]
    if sel_ccy != "ALL":
        view = view.loc[view["currency"] == sel_ccy]
    if search_id.strip():
        q = search_id.strip().lower()
        view = view.loc[
            view["trade_id"].str.lower().str.contains(q)
            | view["borrower_id"].str.lower().str.contains(q)
            | view["break_id"].str.lower().str.contains(q)
        ]

    m1, m2, m3, m4 = st.columns(4)
    _kpi_card(m1, "Filtered Break Rows", f"{len(view):,}", f"{100.0 * len(view) / max(len(exc), 1):.1f}% of Queue", "Matching active filters", accent=NAVY)
    _kpi_card(m2, "Unique Trades Affected", f"{view['trade_id'].nunique():,}", "Deduplicated IDs", "Across selected controls", accent=COBALT)
    _kpi_card(m3, "Direct Impact at Risk", f"${view['direct_impact_at_risk_usd'].sum() / 1e6:,.2f}M", "Unsecured / FX / Dup", "Scoped break exposure", accent=AMBER, badge_bg="#FFFBEB", badge_fg="#92400E")
    _kpi_card(m4, "Incremental RWA Impact", f"${view['rwa_impact_usd'].sum() / 1e6:,.2f}M", "Basel III RW", "8% CET1 = " + f"${view['rwa_impact_usd'].sum() * 0.08 / 1e6:,.2f}M", accent=CRIMSON, badge_bg="#FEF2F2", badge_fg="#991B1B")

    if not view.empty:
        with st.container(border=True):
            issue_agg = (
                view.groupby(["issue_type", "currency"], as_index=False)
                .agg(breaks=("break_id", "count"), rwa_m=("rwa_impact_usd", lambda s: s.sum() / 1e6))
                .sort_values("breaks", ascending=True)
            )
            fig_slice = px.bar(
                issue_agg,
                x="breaks",
                y="issue_type",
                color="currency",
                color_discrete_sequence=[NAVY, COBALT, TEAL, AMBER, CRIMSON],
                orientation="h",
                title="Filtered Exception Taxonomy by Issue Type & Booking Currency",
                labels={"breaks": "Break Count", "issue_type": "Issue Type", "currency": "Currency"},
                hover_data={"rwa_m": ":.2f"},
            )
            fig_slice.update_layout(margin={"t": 50, "b": 35, "l": 195, "r": 25})
            st.plotly_chart(_apply_plotly_style(fig_slice, height=320), width="stretch")

    with st.container(border=True):
        st.markdown("#### Exception Audit Log & Export Workbench")
        st.dataframe(
            view.head(500),
            width="stretch",
            hide_index=True,
            column_order=[
                "break_id",
                "trade_id",
                "borrower_id",
                "currency",
                "severity",
                "remediation_sla_hours",
                "issue_type",
                "root_cause_owner",
                "direct_impact_at_risk_usd",
                "rwa_impact_usd",
            ],
            column_config={
                "break_id": st.column_config.TextColumn("Break ID", width="small", pinned=True),
                "trade_id": st.column_config.TextColumn("Trade ID", width="small"),
                "borrower_id": st.column_config.TextColumn("Borrower", width="small"),
                "currency": st.column_config.TextColumn("CCY", width="small"),
                "severity": st.column_config.TextColumn("Severity", width="small"),
                "remediation_sla_hours": st.column_config.NumberColumn("SLA", format="%d hrs", width="small"),
                "issue_type": st.column_config.TextColumn("Issue Type"),
                "root_cause_owner": st.column_config.TextColumn("Owner"),
                "direct_impact_at_risk_usd": st.column_config.NumberColumn("Direct Risk", format="$%,.0f"),
                "rwa_impact_usd": st.column_config.NumberColumn("RWA Impact", format="$%,.0f"),
            },
        )
        if len(view) > 500:
            st.caption(f"Showing top 500 preview rows for browser speed; CSV download exports all {len(view):,} filtered breaks.")

        d1, d2, d3, d4 = st.columns(4)
        d1.download_button(
            label="Filtered Remediation Pack (.csv)",
            data=view.to_csv(index=False).encode("utf-8"),
            file_name="bcbs239_filtered_remediation_pack.csv",
            mime="text/csv",
            width="stretch",
        )
        d2.download_button(
            label="Regulatory Attestation Gate (.json)",
            data=json.dumps(att, indent=2).encode("utf-8"),
            file_name="attestation_report.json",
            mime="application/json",
            width="stretch",
        )
        if data.get("excel_pack_bytes"):
            d3.download_button(
                label="Executive Control Pack (.xlsx)",
                data=data["excel_pack_bytes"],
                file_name="BCBS239_Control_Pack.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                width="stretch",
            )
        if data.get("commentary_md"):
            d4.download_button(
                label="DoD Variance Commentary (.md)",
                data=data["commentary_md"].encode("utf-8"),
                file_name="executive_commentary.md",
                mime="text/markdown",
                width="stretch",
            )


def main() -> None:
    """Render the BCBS 239 Risk Data Reconciliation & Control Testing Workbench."""
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)
    data = load_control_outputs()
    sim = compute_simulation_state(data)
    apply_sim_to_triage = render_sidebar(data, sim)
    _render_header_and_gate(data, sim)

    tab1, tab2, tab3 = st.tabs(
        [
            "1. Executive Control Pack & Tie-Out",
            "2. Multi-Day SLA Trend & Concentration",
            "3. Exception Triage & Sign-Off",
        ]
    )
    with tab1:
        render_tab1_executive(data, sim)
    with tab2:
        render_tab2_trends(data)
    with tab3:
        render_tab3_triage(data, sim, apply_sim_to_triage)


if __name__ == "__main__":
    main()
