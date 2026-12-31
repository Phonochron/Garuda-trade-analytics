import base64
import html
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.ai_assistant import ask_gemini, build_context, load_tables, needs_trade_data

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data" / "processed"

st.set_page_config(
    page_title="Garuda Trade — Ekspor Indonesia 2020–2025",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

PRIMARY = "#0F4C5C"
SECONDARY = "#B45309"
MUTED = "#94A3B8"
NEG = "#B91C1C"
INK = "#14181F"
LINE = "#E5E2DC"

PARTNER_COLORS = {
    "China": "#0F4C5C",
    "United States": "#2563EB",
    "India": "#B45309",
    "Japan": "#475569",
    "South Korea": "#B91C1C",
}

CLUSTER_COLORS = {
    "Skala Besar & Tumbuh Tinggi": "#0F4C5C",
    "Skala Besar & Melambat": "#94A3B8",
    "Data Kurang Lengkap": "#B91C1C",
}

NAV_ITEMS = [
    ("overview", "Ringkasan", ":material/space_dashboard:"),
    ("trends", "Tren Produk", ":material/show_chart:"),
    ("potential", "Analisis Potensi", ":material/bubble_chart:"),
    ("cluster", "Clustering ML", ":material/hub:"),
    ("recommend", "Rekomendasi", ":material/workspace_premium:"),
]


@st.cache_resource
def get_garuda_b64():
    p = BASE_DIR / "assets" / "garuda_icon.png"
    return base64.b64encode(p.read_bytes()).decode("ascii")


def inject_css():
    garuda_b64 = get_garuda_b64()
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=Inter:wght@400;500;600;700&display=swap');

        html, body, [class*="css"] {
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif !important;
        }

        .stApp {
            background-color: #F8F7F4;
            color: #14181F;
        }

        header[data-testid="stHeader"] {
            background-color: #F8F7F4 !important;
            border-bottom: 1px solid #ECE9E2;
            height: 2.5rem;
        }

        .block-container {
            padding: 1rem 2rem 2.2rem 2rem;
            max-width: 1380px;
        }

        [data-testid="stSidebar"] {
            background-color: #111827 !important;
            border-right: 1px solid #1F2937;
        }

        [data-testid="stSidebarHeader"] {
            height: 2.75rem !important;
            min-height: 2.75rem !important;
            padding: 0.55rem 0.7rem 0.25rem 0.9rem !important;
            margin-bottom: 0 !important;
        }

        [data-testid="stSidebarCollapseButton"] button {
            width: 28px !important;
            height: 28px !important;
            min-height: 28px !important;
            padding: 0 !important;
            border-radius: 6px !important;
            border: 1px solid #2A3548 !important;
            background-color: rgba(255, 255, 255, 0.04) !important;
            color: #9CA3AF !important;
            display: flex !important;
            align-items: center !important;
            justify-content: center !important;
            transition: all 0.16s ease !important;
        }

        [data-testid="stSidebarCollapseButton"] button:hover {
            background-color: rgba(15, 76, 92, 0.35) !important;
            border-color: #1A6B7F !important;
            color: #FFFFFF !important;
        }

        [data-testid="stSidebarCollapseButton"] button span,
        [data-testid="stSidebarCollapseButton"] button svg {
            display: none !important;
        }

        [data-testid="stSidebarCollapseButton"] button::before {
            content: "◧";
            font-size: 14px;
            line-height: 1;
            color: currentColor;
        }

        [data-testid="stExpandSidebarButton"] {
            width: 28px !important;
            height: 28px !important;
            min-height: 28px !important;
            padding: 0 !important;
            border-radius: 6px !important;
            border: 1px solid #D6D2C9 !important;
            background-color: #FFFFFF !important;
            color: #475569 !important;
            display: flex !important;
            align-items: center !important;
            justify-content: center !important;
            transition: all 0.16s ease !important;
        }

        [data-testid="stExpandSidebarButton"]:hover {
            background-color: #0F4C5C !important;
            border-color: #0F4C5C !important;
            color: #FFFFFF !important;
        }

        [data-testid="stExpandSidebarButton"] span,
        [data-testid="stExpandSidebarButton"] svg {
            display: none !important;
        }

        [data-testid="stExpandSidebarButton"]::before {
            content: "◧";
            font-size: 14px;
            line-height: 1;
            color: currentColor;
        }

        [data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {
            padding: 0.6rem 1rem 1.5rem 1rem !important;
        }

        [data-testid="stSidebar"] [data-testid="stVerticalBlock"] {
            gap: 0.52rem !important;
        }

        [data-testid="stSidebar"] [data-testid="stElementContainer"] {
            margin-bottom: 0 !important;
        }

        [data-testid="stSidebar"] p,
        [data-testid="stSidebar"] span,
        [data-testid="stSidebar"] label {
            color: #E5E7EB;
        }

        [data-testid="stSidebar"] .stButton > button {
            width: 100%;
            display: flex !important;
            align-items: center !important;
            justify-content: flex-start !important;
            text-align: left !important;
            gap: 0.55rem;
            border-radius: 7px;
            padding: 0.48rem 0.75rem;
            min-height: 2.35rem;
            font-size: 0.85rem;
            font-weight: 500;
            transition: all 0.16s ease;
            box-shadow: none !important;
        }

        [data-testid="stSidebar"] .stButton > button > div {
            display: flex !important;
            align-items: center !important;
            justify-content: flex-start !important;
            gap: 0.55rem;
            width: 100%;
        }

        [data-testid="stSidebar"] .stButton > button p {
            text-align: left !important;
            margin: 0 !important;
        }

        [data-testid="stSidebar"] .stButton > button[kind="secondary"] {
            background-color: transparent !important;
            border: 1px solid transparent !important;
            color: #CBD5E1 !important;
        }

        [data-testid="stSidebar"] .stButton > button[kind="secondary"]:hover {
            background-color: rgba(255, 255, 255, 0.08) !important;
            color: #FFFFFF !important;
        }

        [data-testid="stSidebar"] .stButton > button[kind="primary"] {
            background-color: #0F4C5C !important;
            border: 1px solid #1A6B7F !important;
            color: #FFFFFF !important;
            font-weight: 600 !important;
        }

        [data-testid="stSidebar"] [data-testid="stMultiSelect"] div[data-baseweb="select"] > div {
            background-color: #1F2937 !important;
            border: 1px solid #374151 !important;
            color: #F3F4F6 !important;
            border-radius: 6px !important;
        }

        [data-testid="stSidebar"] [data-testid="stMultiSelect"] div[data-baseweb="select"] > div > div {
            background-color: transparent !important;
        }

        [data-testid="stSidebar"] [data-testid="stMultiSelect"] svg {
            fill: #9CA3AF !important;
            color: #9CA3AF !important;
        }

        [data-testid="stSidebar"] .stMultiSelect label p {
            margin-top: 0.25rem !important;
            margin-bottom: 0.25rem !important;
        }

        [data-testid="stSidebar"] .stSlider {
            margin-top: 0.45rem !important;
        }

        [data-testid="stSidebar"] span[data-baseweb="tag"] {
            background-color: #0F4C5C !important;
            color: #FFFFFF !important;
        }

        [data-testid="stSidebar"] .stSlider label p,
        [data-testid="stSidebar"] .stMultiSelect label p {
            color: #9CA3AF !important;
            font-size: 0.72rem !important;
            text-transform: uppercase;
            letter-spacing: 0.06em;
            font-weight: 600;
        }

        .sb-brand {
            padding: 0 0 1rem 0;
            border-bottom: 1px solid #1F2937;
            margin-bottom: 0.85rem;
        }

        .sb-name {
            font-size: 0.98rem;
            font-weight: 700;
            letter-spacing: 0.03em;
            color: #FFFFFF !important;
        }

        .sb-sub {
            font-family: 'IBM Plex Mono', monospace;
            font-size: 0.67rem;
            color: #9CA3AF !important;
            margin-top: 4px;
        }

        .sb-sec {
            display: block;
            font-size: 0.68rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.1em;
            color: #94A3B8 !important;
            margin: 0.25rem 0 0.35rem 0;
            line-height: 1.4;
        }

        .sb-divider {
            border-top: 1px solid #1F2937;
            margin: 1rem 0 0.45rem 0;
        }

        .sb-foot {
            margin-top: 1.1rem;
            padding-top: 0.85rem;
            border-top: 1px solid #1F2937;
            font-size: 0.73rem;
            color: #9CA3AF !important;
            line-height: 1.55;
        }

        .page-head {
            display: flex;
            justify-content: space-between;
            align-items: baseline;
            border-bottom: 1px solid #DDD9D0;
            padding-bottom: 0.6rem;
            margin-bottom: 0.95rem;
        }

        .page-title {
            font-size: 1.48rem;
            font-weight: 700;
            color: #14181F;
            letter-spacing: -0.02em;
            margin: 0;
        }

        .page-desc {
            font-size: 0.84rem;
            color: #64748B;
            margin: 2px 0 0 0;
        }

        .scope-chip {
            font-family: 'IBM Plex Mono', monospace;
            font-size: 0.73rem;
            color: #0F4C5C;
            background: #E8F0F2;
            padding: 0.25rem 0.62rem;
            border-radius: 5px;
            white-space: nowrap;
        }

        .stTabs [data-baseweb="tab-list"] {
            gap: 0.4rem;
            border-bottom: 1px solid #E5E2DC;
            margin-bottom: 0.9rem;
        }

        .stTabs [data-baseweb="tab"] {
            background: transparent;
            border: none;
            color: #64748B;
            font-size: 0.86rem;
            font-weight: 500;
            padding: 0.5rem 0.9rem;
            border-bottom: 2px solid transparent;
        }

        .stTabs [aria-selected="true"] {
            color: #0F4C5C !important;
            font-weight: 600 !important;
            border-bottom: 2px solid #0F4C5C !important;
        }

        .kpi {
            background: #FFFFFF;
            border: 1px solid #E5E2DC;
            border-radius: 8px;
            padding: 0.9rem 1.05rem;
            transition: border-color 0.16s ease;
            height: 100%;
        }

        .kpi:hover {
            border-color: #0F4C5C;
        }

        .kpi-lbl {
            font-size: 0.71rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.06em;
            color: #64748B;
            margin-bottom: 0.28rem;
        }

        .kpi-val {
            font-family: 'IBM Plex Mono', monospace;
            font-size: 1.42rem;
            font-weight: 600;
            color: #14181F;
            line-height: 1.15;
        }

        .kpi-note {
            font-size: 0.75rem;
            color: #64748B;
            margin-top: 0.28rem;
        }

        .kpi-note.neg { color: #B91C1C; }
        .kpi-note.pos { color: #0F4C5C; }

        .callout {
            background: #FFFBF5;
            border: 1px solid #F0DFC2;
            border-radius: 10px;
            padding: 0.78rem 1.05rem;
            font-size: 0.83rem;
            color: #4A3518;
            margin: 0.6rem 0 0.9rem 0;
            line-height: 1.5;
        }

        .callout.teal {
            background: #F4F8F9;
            border-color: #CFE0E4;
            color: #163E49;
        }

        .callout.red {
            background: #FDF6F6;
            border-color: #EED2D2;
            color: #6B1F1F;
        }

        .rec-row {
            background: #FFFFFF;
            border: 1px solid #E5E2DC;
            border-radius: 8px;
            padding: 0.85rem 1.1rem;
            margin-bottom: 0.6rem;
            transition: border-color 0.16s ease;
        }

        .rec-row:hover { border-color: #0F4C5C; }

        .rec-top {
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 1rem;
        }

        .rec-rank {
            font-family: 'IBM Plex Mono', monospace;
            font-size: 0.76rem;
            font-weight: 600;
            color: #0F4C5C;
            background: #E8F0F2;
            padding: 0.16rem 0.5rem;
            border-radius: 4px;
            margin-right: 0.5rem;
        }

        .rec-name {
            font-size: 0.96rem;
            font-weight: 600;
            color: #14181F;
        }

        .rec-score {
            font-family: 'IBM Plex Mono', monospace;
            font-size: 1.08rem;
            font-weight: 600;
            color: #0F4C5C;
            white-space: nowrap;
        }

        .rec-bar-bg {
            background: #EFECE6;
            height: 5px;
            border-radius: 99px;
            margin: 0.45rem 0 0.4rem 0;
            overflow: hidden;
        }

        .rec-bar-fill {
            background: #0F4C5C;
            height: 100%;
            border-radius: 99px;
        }

        .rec-detail {
            font-size: 0.80rem;
            color: #64748B;
            line-height: 1.45;
        }

        .cluster-card {
            background: #FFFFFF;
            border: 1px solid #E5E2DC;
            border-top: 3px solid #0F4C5C;
            border-radius: 8px;
            padding: 0.9rem 1rem;
            height: 100%;
        }

        .cluster-card.muted { border-top-color: #94A3B8; }
        .cluster-card.warn { border-top-color: #B91C1C; }

        .cluster-name {
            font-size: 0.9rem;
            font-weight: 700;
            color: #14181F;
            margin-bottom: 0.35rem;
        }

        .cluster-stat {
            font-family: 'IBM Plex Mono', monospace;
            font-size: 0.78rem;
            color: #475569;
            line-height: 1.65;
        }

        div[data-testid="stDataFrame"] {
            border: 1px solid #E5E2DC;
            border-radius: 8px;
            overflow: hidden;
        }

        .stDownloadButton button {
            background-color: #FFFFFF;
            border: 1px solid #CBD5E1;
            color: #14181F;
            border-radius: 6px;
            font-size: 0.82rem;
            font-weight: 500;
        }

        .stDownloadButton button:hover {
            border-color: #0F4C5C;
            color: #0F4C5C;
        }

        div[data-testid="stPopover"] {
            position: fixed !important;
            right: 26px !important;
            bottom: 24px !important;
            z-index: 9999 !important;
            width: auto !important;
        }

        div[data-testid="stPopover"] > button,
        button[data-testid="stPopoverButton"] {
            background-color: #FFFFFF !important;
            background-image: url("data:image/png;base64,__GARUDA_B64__") !important;
            background-repeat: no-repeat !important;
            background-position: center !important;
            background-size: 40px 40px !important;
            color: transparent !important;
            border: 1.5px solid #DDD9D0 !important;
            border-radius: 50% !important;
            width: 56px !important;
            height: 56px !important;
            min-width: 56px !important;
            min-height: 56px !important;
            padding: 0 !important;
            display: flex !important;
            align-items: center !important;
            justify-content: center !important;
            box-shadow: 0 6px 20px rgba(20, 24, 31, 0.14) !important;
            transition: transform 0.18s ease, box-shadow 0.18s ease, border-color 0.18s ease !important;
        }

        div[data-testid="stPopover"] > button:hover,
        button[data-testid="stPopoverButton"]:hover {
            background-color: #FFFFFF !important;
            border-color: #0F4C5C !important;
            transform: scale(1.06) !important;
            box-shadow: 0 10px 26px rgba(15, 76, 92, 0.22) !important;
        }

        div[data-testid="stPopover"] > button > *,
        button[data-testid="stPopoverButton"] > * {
            display: none !important;
        }

        div[data-testid="stPopoverBody"] {
            width: 440px !important;
            max-width: calc(100vw - 32px) !important;
            max-height: 82vh !important;
            overflow-y: auto !important;
            border: 1px solid #DDD9D0 !important;
            border-radius: 16px !important;
            background-color: #FFFFFF !important;
            padding: 0.85rem 0.9rem !important;
            box-shadow: 0 20px 50px rgba(20, 24, 31, 0.16) !important;
        }

        div[data-testid="InputInstructions"] {
            display: none !important;
        }

        div[data-testid="stPopoverBody"] [data-testid="stForm"] {
            background-color: #FFFFFF !important;
            border: none !important;
            border-top: 1px solid #ECE9E2 !important;
            padding: 0.55rem 0 0 0 !important;
            margin-top: 0.35rem !important;
        }

        div[data-testid="stPopoverBody"] [data-baseweb="input"] {
            background-color: #F8F7F4 !important;
            border: 1px solid #E5E2DC !important;
            border-radius: 10px !important;
            box-shadow: none !important;
            height: 42px !important;
            min-height: 42px !important;
            display: flex !important;
            align-items: center !important;
        }

        div[data-testid="stPopoverBody"] [data-baseweb="input"]:focus-within {
            background-color: #FFFFFF !important;
            border-color: #0F4C5C !important;
            box-shadow: 0 0 0 2px rgba(15, 76, 92, 0.12) !important;
        }

        div[data-testid="stPopoverBody"] input[type="text"] {
            background-color: transparent !important;
            border: none !important;
            color: #14181F !important;
            padding: 0 0.75rem !important;
            height: 40px !important;
            line-height: 40px !important;
        }

        div[data-testid="stPopoverBody"] button[kind="primaryFormSubmit"] {
            background-color: #0F4C5C !important;
            border: 1px solid #0F4C5C !important;
            color: #FFFFFF !important;
            border-radius: 10px !important;
            height: 42px !important;
            min-height: 42px !important;
            font-weight: 600 !important;
            padding: 0 !important;
            margin: 0 !important;
        }

        div[data-testid="stPopoverBody"] button[kind="primaryFormSubmit"]:hover {
            background-color: #0B3A47 !important;
        }

        .ai-head {
            background: #FFFFFF;
            border: 1px solid #ECE9E2;
            border-radius: 12px;
            padding: 0 0.75rem;
            display: flex;
            align-items: center;
            justify-content: space-between;
            height: 46px;
            box-sizing: border-box;
            margin: 0;
        }

        .ai-brand {
            display: flex;
            align-items: center;
            gap: 0.55rem;
        }

        .ai-logo {
            width: 28px;
            height: 28px;
            border-radius: 50%;
            object-fit: contain;
            border: 1px solid #ECE9E2;
            background: #FFFFFF;
        }

        div[data-testid="stPopoverBody"] [data-testid="stMarkdownContainer"] {
            margin: 0 !important;
            padding: 0 !important;
            line-height: 1 !important;
        }

        div[data-testid="stPopoverBody"] [data-testid="stElementContainer"] {
            margin: 0 !important;
            padding: 0 !important;
        }

        .st-key-float_ai_clear {
            margin: 0 !important;
            padding: 0 !important;
        }

        .st-key-float_ai_clear button {
            background-color: #F8F7F4 !important;
            border: 1px solid #E5E2DC !important;
            color: #475569 !important;
            border-radius: 12px !important;
            height: 46px !important;
            min-height: 46px !important;
            max-height: 46px !important;
            box-sizing: border-box !important;
            padding: 0 !important;
            margin: 0 !important;
            transition: all 0.16s ease !important;
        }

        .st-key-float_ai_clear button:hover {
            background-color: #E8F0F2 !important;
            border-color: #0F4C5C !important;
            color: #0F4C5C !important;
        }

        .st-key-float_ai_clear button svg,
        .st-key-float_ai_clear button span {
            color: #475569 !important;
            fill: #475569 !important;
        }

        .st-key-float_ai_clear button:hover svg,
        .st-key-float_ai_clear button:hover span {
            color: #0F4C5C !important;
            fill: #0F4C5C !important;
        }

        .st-key-fq_1 button,
        .st-key-fq_2 button {
            background-color: #F8F7F4 !important;
            border: 1px solid #E5E2DC !important;
            color: #334155 !important;
            border-radius: 8px !important;
            font-size: 0.80rem !important;
            font-weight: 500 !important;
            min-height: 2.2rem !important;
            transition: all 0.15s ease !important;
        }

        .st-key-fq_1 button:hover,
        .st-key-fq_2 button:hover {
            border-color: #0F4C5C !important;
            color: #0F4C5C !important;
            background-color: #E8F0F2 !important;
        }

        .ai-welcome {
            background: #F8F7F4;
            border: 1px solid #ECE9E2;
            border-radius: 12px;
            padding: 1rem 1.05rem;
            margin-top: 0.25rem;
        }

        .ai-welcome-kicker {
            font-family: 'IBM Plex Mono', monospace;
            font-size: 0.65rem;
            letter-spacing: 0.08em;
            color: #B45309;
            font-weight: 600;
            text-transform: uppercase;
            margin-bottom: 0.35rem;
        }

        .ai-welcome-title {
            font-size: 0.96rem;
            font-weight: 700;
            color: #14181F;
            margin-bottom: 0.28rem;
            line-height: 1.25;
        }

        .ai-welcome-desc {
            font-size: 0.80rem;
            color: #64748B;
            line-height: 1.48;
            margin-bottom: 0.65rem;
        }

        .ai-chips {
            display: flex;
            flex-wrap: wrap;
            gap: 0.35rem;
        }

        .ai-chip {
            font-size: 0.71rem;
            font-weight: 500;
            color: #0F4C5C;
            background: #FFFFFF;
            border: 1px solid #E5E2DC;
            border-radius: 999px;
            padding: 0.18rem 0.58rem;
        }

        .bubble ul {
            margin: 0.2rem 0 0.42rem 1.05rem;
            padding: 0;
        }

        .bubble li {
            margin: 0 0 0.22rem 0;
        }

        .bubble li:last-child {
            margin-bottom: 0;
        }

        .ai-title {
            font-size: 0.90rem;
            font-weight: 700;
            color: #14181F;
            line-height: 1.15;
        }

        .ai-sub {
            font-size: 0.69rem;
            color: #64748B;
            margin-top: 2px;
        }

        .ai-dot {
            width: 7px;
            height: 7px;
            background: #16A34A;
            border-radius: 50%;
            display: inline-block;
            margin-right: 5px;
        }

        .ai-status {
            font-family: 'IBM Plex Mono', monospace;
            font-size: 0.66rem;
            color: #0F4C5C;
            background: #E8F0F2;
            padding: 0.18rem 0.48rem;
            border-radius: 999px;
            display: flex;
            align-items: center;
        }

        .chat-wrap {
            display: flex;
            flex-direction: column;
            gap: 0.55rem;
            padding: 0.25rem 0.1rem;
        }

        .msg-row {
            display: flex;
            width: 100%;
        }

        .msg-row.user {
            justify-content: flex-end;
        }

        .msg-row.ai {
            justify-content: flex-start;
        }

        .bubble {
            max-width: 86%;
            padding: 0.55rem 0.82rem;
            font-size: 0.83rem;
            line-height: 1.42;
            word-wrap: break-word;
            white-space: normal;
        }

        .bubble p {
            margin: 0 0 0.42rem 0;
        }

        .bubble p:last-child {
            margin-bottom: 0;
        }

        .bubble.user {
            background-color: #0F4C5C;
            color: #FFFFFF;
            border-radius: 14px 14px 4px 14px;
        }

        .bubble.ai {
            background-color: #FFFFFF;
            color: #14181F;
            border: 1px solid #E5E2DC;
            border-radius: 14px 14px 14px 4px;
        }
        </style>
        """.replace("__GARUDA_B64__", garuda_b64),
        unsafe_allow_html=True,
    )


def style_fig(fig, height=340, title=None):
    fig.update_layout(
        height=height,
        title=dict(text=title, font=dict(size=13, color=INK, family="Inter, sans-serif"), x=0, y=0.96) if title else None,
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        font=dict(family="Inter, sans-serif", color="#475569", size=11.5),
        margin=dict(l=16, r=16, t=44 if title else 22, b=52),
        hoverlabel=dict(bgcolor="#14181F", bordercolor="#14181F", font_color="#FFFFFF"),
        legend=dict(
            bgcolor="rgba(0,0,0,0)",
            orientation="h",
            yanchor="top",
            y=-0.22,
            xanchor="center",
            x=0.5,
            title_text="",
            font=dict(size=11, color="#475569"),
        ),
    )
    fig.update_xaxes(showgrid=False, linecolor=LINE, tickfont=dict(color="#64748B"))
    fig.update_yaxes(gridcolor="#EFECE6", zerolinecolor=LINE, linecolor="rgba(0,0,0,0)", tickfont=dict(color="#64748B"))
    return fig


def short_produk(text, n=46):
    s = str(text).split(";")[0].strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def fmt_usd(val):
    if pd.isna(val):
        return "—"
    abs_v = abs(val)
    sign = "-" if val < 0 else ""
    if abs_v >= 1e9:
        return f"{sign}${abs_v / 1e9:,.2f}B"
    if abs_v >= 1e6:
        return f"{sign}${abs_v / 1e6:,.1f}M"
    return f"{sign}${abs_v:,.0f}"


@st.cache_data(ttl=300)
def load_all_data():
    trade = pd.read_csv(DATA_DIR / "trade_clean.csv", dtype={"hs_code": str})
    trade["hs_code"] = trade["hs_code"].str.zfill(4)
    trade["produk_short"] = trade["produk"].apply(short_produk)
    trade["trade_value"] = pd.to_numeric(trade["trade_value"], errors="coerce")

    scores = pd.read_csv(DATA_DIR / "analysis_scores.csv", dtype={"hs_code": str})
    scores["hs_code"] = scores["hs_code"].str.zfill(4)
    scores["produk_short"] = scores["produk"].apply(short_produk)

    cluster_eval = pd.read_csv(DATA_DIR / "cluster_eval.csv")
    cluster_profiles = pd.read_csv(DATA_DIR / "cluster_profiles.csv")
    sens_sum = pd.read_csv(DATA_DIR / "sensitivity_summary.csv")
    sens_cmp = pd.read_csv(DATA_DIR / "sensitivity_rank_compare.csv", dtype={"hs_code": str})
    sens_cmp["hs_code"] = sens_cmp["hs_code"].str.zfill(4)
    top5 = pd.read_csv(DATA_DIR / "recommendations_top5.csv", dtype={"hs_code": str})
    top5["hs_code"] = top5["hs_code"].str.zfill(4)
    top5["produk_short"] = top5["produk"].apply(short_produk)

    meta = json.loads((DATA_DIR / "analysis_meta.json").read_text(encoding="utf-8"))
    return trade, scores, cluster_eval, cluster_profiles, sens_sum, sens_cmp, top5, meta


def kpi(label, value, note, tone=""):
    st.markdown(
        f"""
        <div class="kpi">
            <div class="kpi-lbl">{label}</div>
            <div class="kpi-val">{value}</div>
            <div class="kpi-note {tone}">{note}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def page_header(title, desc, scope):
    st.markdown(
        f"""
        <div class="page-head">
            <div>
                <h1 class="page-title">{title}</h1>
                <p class="page-desc">{desc}</p>
            </div>
            <div class="scope-chip">{scope}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def reason_ineligible(row):
    reasons = []
    if row["years_present"] < 4:
        reasons.append(f"data {int(row['years_present'])}/6 thn")
    if pd.isna(row["total_export_usd"]) or row["total_export_usd"] < 10_000_000:
        reasons.append("total <$10M")
    if row["small_base_flag"]:
        reasons.append("basis awal <$1M")
    return ", ".join(reasons) if reasons else "indikator kurang"


@st.cache_resource
def warm_ai_cache():
    load_tables()
    return True


def main():
    inject_css()
    warm_ai_cache()
    trade, scores, cluster_eval, cluster_profiles, sens_sum, sens_cmp, top5, meta = load_all_data()

    all_partners = sorted(trade["partner"].unique().tolist())
    min_y, max_y = int(trade["year"].min()), int(trade["year"].max())

    if "page" not in st.session_state:
        st.session_state["page"] = "overview"
    if "partners" not in st.session_state:
        st.session_state["partners"] = all_partners
    if "years" not in st.session_state:
        st.session_state["years"] = (min_y, max_y)

    with st.sidebar:
        st.markdown(
            """
            <div class="sb-brand">
                <div class="sb-name">GARUDA TRADE</div>
                <div class="sb-sub">UN Comtrade · HS-4 Analytics</div>
            </div>
            <div class="sb-sec">Navigasi</div>
            <div style="height:12px"></div>
            """,
            unsafe_allow_html=True,
        )

        for key, label, icon in NAV_ITEMS:
            btn_type = "primary" if st.session_state["page"] == key else "secondary"
            if st.button(label, key=f"nav_{key}", icon=icon, type=btn_type, use_container_width=True):
                st.session_state["page"] = key
                st.rerun()

        st.markdown('<div class="sb-divider"></div>', unsafe_allow_html=True)
        sel_partners = st.multiselect("Negara Partner", all_partners, key="partners")
        sel_years = st.slider("Rentang Tahun", min_value=min_y, max_value=max_y, key="years")

        st.markdown("<div style='height:0.35rem'></div>", unsafe_allow_html=True)
        if st.button("Reset Filter", key="reset_filters", type="secondary", use_container_width=True):
            st.session_state["partners"] = all_partners
            st.session_state["years"] = (min_y, max_y)
            st.rerun()

        st.markdown(
            """
            <div class="sb-foot">
                UN Comtrade API v1 · 30 HS-4<br>
                USD nominal · NULL ≠ 0
            </div>
            """,
            unsafe_allow_html=True,
        )

    active_partners = sel_partners if sel_partners else all_partners
    tf = trade[
        (trade["partner"].isin(active_partners))
        & (trade["year"] >= sel_years[0])
        & (trade["year"] <= sel_years[1])
    ].copy()
    sf = scores[scores["partner"].isin(active_partners)].copy()
    scope_txt = f"{len(active_partners)} partner · {sel_years[0]}–{sel_years[1]}"
    page = st.session_state["page"]

    if page == "overview":
        page_header(
            "Ringkasan Kinerja Perdagangan",
            "Ekspor, impor, neraca perdagangan, dan kualitas data pada 30 komoditas HS-4 terpilih.",
            scope_txt,
        )
        tab1, tab2 = st.tabs(["Ikhtisar", "Kualitas Data"])

        with tab1:
            exp_total = tf[tf["trade_flow"] == "Export"]["trade_value"].sum()
            imp_total = tf[tf["trade_flow"] == "Import"]["trade_value"].sum()
            balance = exp_total - imp_total
            comp_pct = (1 - tf["is_missing"].mean()) * 100 if len(tf) else 0.0
            missing_n = int(tf["is_missing"].sum())

            c1, c2, c3, c4 = st.columns(4)
            with c1:
                kpi("Total Ekspor", fmt_usd(exp_total), "Nominal USD", "pos")
            with c2:
                kpi("Total Impor", fmt_usd(imp_total), "Nominal USD", "")
            with c3:
                kpi("Neraca", fmt_usd(balance), "Surplus" if balance >= 0 else "Defisit", "pos" if balance >= 0 else "neg")
            with c4:
                kpi("Kelengkapan", f"{comp_pct:.1f}%", f"{missing_n} sel NULL", "neg" if comp_pct < 93 else "")

            st.markdown("<div style='height:0.6rem'></div>", unsafe_allow_html=True)
            col_l, col_r = st.columns([1.2, 1])
            with col_l:
                yr = tf.groupby(["year", "trade_flow"], as_index=False)["trade_value"].sum().sort_values("year")
                fig = px.line(
                    yr, x="year", y="trade_value", color="trade_flow", markers=True,
                    color_discrete_map={"Export": PRIMARY, "Import": MUTED},
                    labels={"trade_value": "USD", "year": "Tahun"},
                )
                fig.update_traces(
                    line=dict(width=2.6),
                    marker=dict(size=7),
                    hovertemplate="<b>%{x}</b><br>%{fullData.name}: $%{y:,.0f}<extra></extra>",
                )
                fig.update_xaxes(dtick=1)
                st.plotly_chart(style_fig(fig, 340, "Tren Ekspor vs Impor per Tahun"), use_container_width=True)

            with col_r:
                bp = tf.groupby(["partner", "trade_flow"], as_index=False)["trade_value"].sum()
                fig2 = px.bar(
                    bp, x="trade_value", y="partner", color="trade_flow", barmode="group", orientation="h",
                    color_discrete_map={"Export": PRIMARY, "Import": MUTED},
                    labels={"trade_value": "USD", "partner": ""},
                )
                fig2.update_traces(hovertemplate="<b>%{y}</b><br>%{fullData.name}: $%{x:,.0f}<extra></extra>")
                st.plotly_chart(style_fig(fig2, 340, "Ekspor & Impor per Partner"), use_container_width=True)

            st.markdown(
                """
                <div class="callout">
                    <b>Catatan Basis 2020 & Harga Komoditas:</b>
                    Ekspor nominal 30 HS-4 naik dari <b>$45,78B (2020)</b> ke puncak <b>$97,44B (2022)</b> (+57,5% di 2021, +35,1% di 2022),
                    lalu terkoreksi ke <b>$78,36B (2025)</b>. CAGR 2020–2025 dipengaruhi basis pandemi dan lonjakan harga komoditas.
                </div>
                """,
                unsafe_allow_html=True,
            )

        with tab2:
            heat_df = tf.groupby(["partner", "year"], as_index=False)["is_missing"].apply(
                lambda s: round((1 - s.mean()) * 100, 1)
            )
            heat_df.columns = ["partner", "year", "completeness_pct"]
            piv = heat_df.pivot(index="partner", columns="year", values="completeness_pct")
            fig_h = px.imshow(
                piv, text_auto=True, aspect="auto",
                color_continuous_scale=[[0, "#F8D7DA"], [0.5, "#FEF3C7"], [1, "#D1E7DD"]],
                zmin=75, zmax=100, labels=dict(color="Lengkap (%)"),
            )
            fig_h.update_traces(
                textfont=dict(color=INK, size=11),
                hovertemplate="<b>%{y} · %{x}</b><br>Kelengkapan: %{z:.1f}%<extra></extra>",
            )
            fig_h.update_xaxes(dtick=1)
            st.plotly_chart(style_fig(fig_h, 290, "Peta Kelengkapan Data per Partner & Tahun (%)"), use_container_width=True)

            miss_tbl = (
                tf[tf["is_missing"]]
                .groupby(["partner", "trade_flow", "year"], as_index=False)
                .size()
                .rename(columns={"size": "jumlah_missing"})
                .sort_values("jumlah_missing", ascending=False)
                .head(15)
            )
            st.markdown("**Irisan dengan Data Kosong (NULL) Terbanyak**")
            st.dataframe(
                miss_tbl,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "partner": "Partner",
                    "trade_flow": "Arus",
                    "year": st.column_config.NumberColumn("Tahun", format="%d"),
                    "jumlah_missing": st.column_config.NumberColumn("Jumlah NULL", format="%d"),
                },
            )

    elif page == "trends":
        page_header(
            "Tren Produk & Negara",
            "Analisis mendalam per komoditas HS-4 lintas negara partner dan tahun.",
            scope_txt,
        )
        prod_opts = trade[["hs_code", "produk_short"]].drop_duplicates().sort_values("hs_code")
        labels = [f"{r.hs_code} — {r.produk_short}" for r in prod_opts.itertuples(index=False)]

        col_sel, col_flow = st.columns([2, 1])
        with col_sel:
            chosen_lbl = st.selectbox("Pilih Komoditas HS-4", labels, index=0)
        with col_flow:
            flow_mode = st.radio("Arus", ["Export", "Import", "Keduanya"], horizontal=True)
        chosen_hs = chosen_lbl.split(" — ")[0]

        sub = tf[tf["hs_code"] == chosen_hs].copy()
        exp_sub = sub[sub["trade_flow"] == "Export"]
        imp_sub = sub[sub["trade_flow"] == "Import"]
        best_row = scores[(scores["hs_code"] == chosen_hs) & (scores["partner"].isin(active_partners)) & (scores["eligible"])]
        best_score = best_row["composite_score"].max() if len(best_row) else np.nan

        c1, c2, c3 = st.columns(3)
        with c1:
            kpi(f"Ekspor HS {chosen_hs}", fmt_usd(exp_sub["trade_value"].sum()), "Sesuai filter aktif", "pos")
        with c2:
            kpi(f"Impor HS {chosen_hs}", fmt_usd(imp_sub["trade_value"].sum()), "Sesuai filter aktif", "")
        with c3:
            kpi("Skor Tertinggi", f"{best_score:.1f}" if pd.notna(best_score) else "—", "Di antara partner terpilih", "pos")

        st.markdown("<div style='height:0.5rem'></div>", unsafe_allow_html=True)
        tab1, tab2 = st.tabs(["Grafik Tren", "Data Tabel"])

        with tab1:
            plot_sub = sub if flow_mode == "Keduanya" else sub[sub["trade_flow"] == flow_mode]
            if flow_mode == "Keduanya":
                g = plot_sub.groupby(["year", "trade_flow"], as_index=False)["trade_value"].sum()
                fig = px.bar(
                    g, x="year", y="trade_value", color="trade_flow", barmode="group",
                    color_discrete_map={"Export": PRIMARY, "Import": MUTED},
                    labels={"trade_value": "USD", "year": "Tahun"},
                )
                fig.update_traces(hovertemplate="<b>%{x}</b><br>%{fullData.name}: $%{y:,.0f}<extra></extra>")
                fig.update_xaxes(dtick=1)
                st.plotly_chart(style_fig(fig, 350, f"Ekspor vs Impor HS {chosen_hs}"), use_container_width=True)
            else:
                fig = px.line(
                    plot_sub.sort_values("year"), x="year", y="trade_value", color="partner", markers=True,
                    color_discrete_map=PARTNER_COLORS, labels={"trade_value": "USD", "year": "Tahun"},
                )
                fig.update_traces(
                    line=dict(width=2.5),
                    marker=dict(size=6.5),
                    hovertemplate="<b>%{fullData.name} · %{x}</b><br>Nilai: $%{y:,.0f}<extra></extra>",
                )
                fig.update_xaxes(dtick=1)
                st.plotly_chart(style_fig(fig, 350, f"{flow_mode} HS {chosen_hs} per Negara Partner"), use_container_width=True)

            top_prod = (
                tf[tf["trade_flow"] == "Export"]
                .groupby(["hs_code", "produk_short"], as_index=False)["trade_value"]
                .sum()
                .sort_values("trade_value", ascending=False)
                .head(10)
            )
            top_prod["label"] = top_prod["hs_code"] + " · " + top_prod["produk_short"]
            fig3 = px.bar(
                top_prod.sort_values("trade_value"), x="trade_value", y="label", orientation="h",
                labels={"trade_value": "Total Ekspor (USD)", "label": ""},
            )
            fig3.update_traces(
                marker_color=PRIMARY,
                hovertemplate="<b>%{y}</b><br>Total Ekspor: $%{x:,.0f}<extra></extra>",
            )
            st.plotly_chart(style_fig(fig3, 330, "Top 10 Komoditas Ekspor (Filter Aktif)"), use_container_width=True)

        with tab2:
            disp = sub[["year", "partner", "trade_flow", "hs_code", "produk", "trade_value", "is_missing"]].sort_values(
                ["year", "partner", "trade_flow"]
            )
            st.dataframe(
                disp,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "year": st.column_config.NumberColumn("Tahun", format="%d"),
                    "partner": "Partner",
                    "trade_flow": "Arus",
                    "hs_code": "HS-4",
                    "produk": "Produk",
                    "trade_value": st.column_config.NumberColumn("Nilai (USD)", format="$%,.0f"),
                    "is_missing": "NULL?",
                },
            )
            st.download_button(
                "Unduh CSV Terfilter",
                disp.to_csv(index=False).encode("utf-8"),
                file_name=f"trade_hs_{chosen_hs}.csv",
                mime="text/csv",
            )

    elif page == "potential":
        elig = sf[sf["eligible"]].copy()
        inelig = sf[~sf["eligible"]].copy()
        page_header(
            "Analisis Potensi Ekspor",
            "Skor komposit berbobot dari nilai ekspor, pertumbuhan CAGR, konsistensi YoY, dan kelengkapan data.",
            f"{len(elig)} eligible / {len(sf)}",
        )

        c1, c2, c3, c4 = st.columns(4)
        with c1:
            kpi("Eligible", f"{len(elig)}", f"dari {len(sf)} pasangan", "pos")
        with c2:
            kpi("Basis Kecil (<$1M)", f"{int(sf['small_base_flag'].sum())}", "CAGR tidak dihitung", "neg")
        with c3:
            avg_sc = elig["composite_score"].mean() if len(elig) else np.nan
            kpi("Rata-rata Skor", f"{avg_sc:.1f}" if pd.notna(avg_sc) else "—", "Skala 0–100", "")
        with c4:
            med_cagr = elig["cagr_pct"].median() if len(elig) else np.nan
            kpi("Median CAGR", f"{med_cagr:.1f}%" if pd.notna(med_cagr) else "—", "Nominal per tahun", "")

        st.markdown("<div style='height:0.5rem'></div>", unsafe_allow_html=True)
        tab1, tab2, tab3 = st.tabs(["Peta & Top 15", "Tabel Skor Lengkap", f"Tidak Eligible ({len(inelig)})"])

        with tab1:
            fig = px.scatter(
                elig, x="cagr_winsor", y="log_export", size="composite_score",
                color="partner", color_discrete_map=PARTNER_COLORS,
                custom_data=["hs_code", "produk_short", "partner", "total_export_usd", "cagr_pct", "pos_yoy_ratio", "completeness_ratio", "composite_score"],
                labels={"cagr_winsor": "CAGR Winsorized (%)", "log_export": "log1p(Total Ekspor USD)"},
            )
            fig.update_traces(
                hovertemplate=(
                    "<b>HS %{customdata[0]} · %{customdata[2]}</b><br>"
                    "%{customdata[1]}<br>"
                    "Total Ekspor: $%{customdata[3]:,.0f}<br>"
                    "CAGR: %{customdata[4]:+.1f}%<br>"
                    "YoY Positif: %{customdata[5]:.0%} · Lengkap: %{customdata[6]:.1%}<br>"
                    "Skor: <b>%{customdata[7]:.2f}</b><extra></extra>"
                )
            )
            st.plotly_chart(style_fig(fig, 410, "Pertumbuhan vs Skala Ekspor (Ukuran = Skor Komposit)"), use_container_width=True)

            col_a, col_b = st.columns([1.3, 1])
            with col_a:
                top15 = elig.sort_values("composite_score", ascending=False).head(15).copy()
                top15["pair"] = top15["hs_code"] + " · " + top15["partner"]
                fig2 = px.bar(
                    top15.sort_values("composite_score"), x="composite_score", y="pair",
                    color="partner", orientation="h", color_discrete_map=PARTNER_COLORS,
                    labels={"composite_score": "Skor Komposit", "pair": ""},
                )
                fig2.update_traces(hovertemplate="<b>%{y}</b><br>Skor: %{x:.2f} / 100<extra></extra>")
                st.plotly_chart(style_fig(fig2, 370, "Top 15 Kombinasi"), use_container_width=True)
            with col_b:
                w_df = pd.DataFrame([
                    {"Indikator": "Nilai Ekspor (log)", "Bobot": meta["weights"]["export"] * 100},
                    {"Indikator": "Pertumbuhan (CAGR)", "Bobot": meta["weights"]["growth"] * 100},
                    {"Indikator": "Konsistensi YoY", "Bobot": meta["weights"]["consistency"] * 100},
                    {"Indikator": "Kelengkapan Data", "Bobot": meta["weights"]["completeness"] * 100},
                ])
                fig_w = px.bar(w_df, x="Bobot", y="Indikator", orientation="h", text="Bobot", labels={"Bobot": "%", "Indikator": ""})
                fig_w.update_traces(
                    marker_color=PRIMARY,
                    texttemplate="%{text:.0f}%",
                    textposition="outside",
                    hovertemplate="<b>%{y}</b><br>Bobot: %{x:.0f}%<extra></extra>",
                )
                st.plotly_chart(style_fig(fig_w, 250, "Bobot 4 Indikator"), use_container_width=True)
                st.markdown(
                    """
                    <div class="callout teal">
                        Ekspor memakai <code>log1p</code>, CAGR di-<i>winsorize</i> (P5–P95).
                        Pasangan basis &lt;$1M, total &lt;$10M, atau data &lt;4 tahun dikeluarkan dari ranking utama.
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

        with tab2:
            q = st.text_input("Cari HS-4, nama produk, atau partner", "", max_chars=80)
            tbl = elig.copy()
            if q.strip():
                mask = (
                    tbl["hs_code"].str.contains(q, case=False, na=False, regex=False)
                    | tbl["produk"].str.contains(q, case=False, na=False, regex=False)
                    | tbl["partner"].str.contains(q, case=False, na=False, regex=False)
                )
                tbl = tbl[mask]
            cols = ["rank", "hs_code", "produk_short", "partner", "total_export_usd", "cagr_pct", "pos_yoy_ratio", "completeness_ratio", "composite_score", "cluster_label"]
            st.dataframe(
                tbl[cols].sort_values("rank").assign(
                    pos_yoy_ratio=lambda d: d["pos_yoy_ratio"] * 100,
                    completeness_ratio=lambda d: d["completeness_ratio"] * 100,
                ),
                use_container_width=True,
                hide_index=True,
                column_config={
                    "rank": st.column_config.NumberColumn("Rank", format="#%d"),
                    "hs_code": "HS-4",
                    "produk_short": "Produk",
                    "partner": "Partner",
                    "total_export_usd": st.column_config.NumberColumn("Total Ekspor (USD)", format="$%,.0f"),
                    "cagr_pct": st.column_config.NumberColumn("CAGR", format="%+.1f%%"),
                    "pos_yoy_ratio": st.column_config.NumberColumn("YoY Positif", format="%.0f%%"),
                    "completeness_ratio": st.column_config.NumberColumn("Kelengkapan", format="%.0f%%"),
                    "composite_score": st.column_config.ProgressColumn("Skor", min_value=0, max_value=100, format="%.2f"),
                    "cluster_label": "Klaster",
                },
            )
            st.download_button(
                "Unduh Skor Eligible CSV",
                tbl[cols].to_csv(index=False).encode("utf-8"),
                file_name="analysis_eligible_scores.csv",
                mime="text/csv",
            )

        with tab3:
            inelig_disp = inelig.copy()
            inelig_disp["alasan_keluar"] = inelig_disp.apply(reason_ineligible, axis=1)
            st.dataframe(
                inelig_disp[["hs_code", "produk_short", "partner", "years_present", "total_export_usd", "cagr_pct", "alasan_keluar"]],
                use_container_width=True,
                hide_index=True,
                column_config={
                    "hs_code": "HS-4",
                    "produk_short": "Produk",
                    "partner": "Partner",
                    "years_present": st.column_config.NumberColumn("Tahun Terisi", format="%d / 6"),
                    "total_export_usd": st.column_config.NumberColumn("Total Ekspor (USD)", format="$%,.0f"),
                    "cagr_pct": st.column_config.NumberColumn("CAGR", format="%+.1f%%"),
                    "alasan_keluar": "Alasan Tidak Eligible",
                },
            )

    elif page == "cluster":
        page_header(
            "Segmentasi K-Means (Pendukung)",
            "Pengelompokan pasangan eligible menggunakan 4 fitur terstandardisasi; ranking tetap dari skor komposit.",
            f"k={meta['best_k']} · sil={meta['best_silhouette']:.4f}",
        )
        elig = sf[sf["eligible"]].copy()
        tab1, tab2 = st.tabs(["Peta & Profil Cluster", "Evaluasi Model"])

        with tab1:
            p_cols = st.columns(len(cluster_profiles))
            card_cls = ["", "muted", "warn"]
            for idx, (col, r) in enumerate(zip(p_cols, cluster_profiles.itertuples(index=False))):
                with col:
                    cls = card_cls[idx] if idx < len(card_cls) else ""
                    st.markdown(
                        f"""
                        <div class="cluster-card {cls}">
                            <div class="cluster-name">C{int(r.cluster_id)} · {r.cluster_label}</div>
                            <div class="cluster-stat">
                                Anggota: <b>{int(r.count)}</b> pasangan<br>
                                Rata-rata Ekspor: {fmt_usd(r.avg_export_usd)}<br>
                                Rata-rata CAGR: {r.avg_cagr_pct:+.1f}%<br>
                                Kelengkapan: {r.avg_completeness * 100:.1f}%<br>
                                Rata-rata Skor: <b>{r.avg_score:.2f}</b>
                            </div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

            st.markdown("<div style='height:0.65rem'></div>", unsafe_allow_html=True)
            fig_c = px.scatter(
                elig, x="cagr_winsor", y="log_export", color="cluster_label", size="composite_score",
                color_discrete_map=CLUSTER_COLORS,
                custom_data=["hs_code", "produk_short", "partner", "cluster_label", "total_export_usd", "cagr_pct", "completeness_ratio", "composite_score"],
                labels={"cagr_winsor": "CAGR Winsorized (%)", "log_export": "log1p(Total Ekspor USD)"},
            )
            fig_c.update_traces(
                hovertemplate=(
                    "<b>HS %{customdata[0]} · %{customdata[2]}</b><br>"
                    "%{customdata[1]}<br>"
                    "Klaster: %{customdata[3]}<br>"
                    "Total Ekspor: $%{customdata[4]:,.0f}<br>"
                    "CAGR: %{customdata[5]:+.1f}% · Lengkap: %{customdata[6]:.1%}<br>"
                    "Skor: <b>%{customdata[7]:.2f}</b><extra></extra>"
                )
            )
            st.plotly_chart(style_fig(fig_c, 420, "Segmentasi Produk–Negara"), use_container_width=True)

        with tab2:
            c1, c2 = st.columns(2)
            with c1:
                fig_e = px.line(cluster_eval, x="k", y="inertia", markers=True, labels={"k": "k", "inertia": "Inertia"})
                fig_e.update_traces(
                    line=dict(color=PRIMARY, width=2.4),
                    marker=dict(size=8),
                    hovertemplate="<b>k = %{x}</b><br>Inertia: %{y:,.2f}<extra></extra>",
                )
                fig_e.update_xaxes(dtick=1)
                st.plotly_chart(style_fig(fig_e, 310, "Elbow Method (Inertia)"), use_container_width=True)
            with c2:
                fig_s = px.bar(cluster_eval, x="k", y="silhouette", text="silhouette", labels={"k": "k", "silhouette": "Silhouette"})
                colors = [PRIMARY if k == meta["best_k"] else "#CBD5E1" for k in cluster_eval["k"]]
                fig_s.update_traces(
                    marker_color=colors,
                    texttemplate="%{text:.4f}",
                    textposition="outside",
                    hovertemplate="<b>k = %{x}</b><br>Silhouette: %{y:.4f}<extra></extra>",
                )
                fig_s.update_xaxes(dtick=1)
                st.plotly_chart(style_fig(fig_s, 310, "Silhouette Score per k"), use_container_width=True)

            st.dataframe(
                cluster_eval,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "k": st.column_config.NumberColumn("Jumlah Cluster (k)", format="%d"),
                    "inertia": st.column_config.NumberColumn("Inertia", format="%,.2f"),
                    "silhouette": st.column_config.NumberColumn("Silhouette Score", format="%.4f"),
                },
            )
            st.markdown(
                """
                <div class="callout red">
                    <b>Keterbatasan:</b> Nilai silhouette <b>0,3057</b> tergolong lemah–sedang (batas antar cluster cukup beririsan).
                    Data hanya 6 titik tahunan sehingga K-Means hanya digunakan sebagai alat bantu segmentasi deskriptif.
                </div>
                """,
                unsafe_allow_html=True,
            )

    elif page == "recommend":
        page_header(
            "Rekomendasi Prioritas & Uji Sensitivitas",
            "Lima kombinasi produk–negara prioritas beserta evaluasi kestabilan peringkat pada 3 skenario uji.",
            "Top 5 · 3 skenario",
        )
        tab1, tab2 = st.tabs(["Top 5 Prioritas", "Uji Sensitivitas"])

        with tab1:
            for r in top5.itertuples(index=False):
                pct = max(0, min(100, float(r.composite_score)))
                st.markdown(
                    f"""
                    <div class="rec-row">
                        <div class="rec-top">
                            <div><span class="rec-rank">#{int(r.rank)}</span><span class="rec-name">HS {r.hs_code} — {r.partner}</span></div>
                            <div class="rec-score">{r.composite_score:.2f} / 100</div>
                        </div>
                        <div class="rec-bar-bg"><div class="rec-bar-fill" style="width:{pct:.1f}%"></div></div>
                        <div class="rec-detail"><b>{r.produk_short}</b> · {r.alasan}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

            st.markdown(
                """
                <div class="callout teal">
                    <b>Tingkat Kepercayaan:</b> Tinggi untuk inti Top 4 (<code>1516-China</code>, <code>8541-United States</code>,
                    <code>2603-China</code>, <code>7113-Japan</code>) yang bertahan di skenario tanpa 2025 dan skenario ekspor +100%.
                    Posisi #5–#6 sensitif terhadap lonjakan 1 tahun dan bobot indikator pertumbuhan.
                </div>
                """,
                unsafe_allow_html=True,
            )

        with tab2:
            labels_map = {
                "A_no_2025": "A. Tahun 2025 Dihapus",
                "B_export_plus_100pct": "B. Ekspor +100% (7202-China)",
                "C_drop_growth": "C. Hapus Indikator CAGR",
            }
            sc_cols = st.columns(3)
            for col, r in zip(sc_cols, sens_sum.itertuples(index=False)):
                with col:
                    kpi(
                        labels_map.get(r.scenario, r.scenario),
                        f"ρ = {r.spearman_rho:.4f}",
                        f"Top 5: {int(r.top5_overlap)}/5 · Top 10: {int(r.top10_overlap)}/10 · Shift maks: {int(r.max_rank_shift)}",
                        "pos" if r.spearman_rho >= 0.9 else "neg",
                    )

            st.markdown("<div style='height:0.5rem'></div>", unsafe_allow_html=True)
            chosen_sc = st.selectbox(
                "Pilih Skenario untuk Melihat Pergeseran Peringkat",
                sens_sum["scenario"].tolist(),
                format_func=lambda x: labels_map.get(x, x),
            )
            cmp_sub = sens_cmp[sens_cmp["scenario"] == chosen_sc].copy()
            top_move = cmp_sub.sort_values("base_rank").head(12).copy()
            top_move["pair"] = top_move["hs_code"] + " · " + top_move["partner"]

            fig_d = go.Figure()
            for r in top_move.itertuples(index=False):
                fig_d.add_trace(
                    go.Scatter(
                        x=[r.base_rank, r.scen_rank], y=[r.pair, r.pair], mode="lines",
                        line=dict(color="#CBD5E1", width=2), showlegend=False, hoverinfo="skip",
                    )
                )
            fig_d.add_trace(go.Scatter(
                x=top_move["base_rank"], y=top_move["pair"], mode="markers", name="Baseline",
                marker=dict(color=PRIMARY, size=10),
                hovertemplate="<b>%{y}</b><br>Baseline Rank: #%{x:.0f}<extra></extra>",
            ))
            fig_d.add_trace(go.Scatter(
                x=top_move["scen_rank"], y=top_move["pair"], mode="markers", name="Sesudah Skenario",
                marker=dict(color=SECONDARY, size=10),
                hovertemplate="<b>%{y}</b><br>Skenario Rank: #%{x:.0f}<extra></extra>",
            ))
            fig_d.update_xaxes(autorange="reversed", title="Peringkat (1 = Terbaik)")
            st.plotly_chart(style_fig(fig_d, 380, f"Perbandingan Top 12 — {labels_map.get(chosen_sc, chosen_sc)}"), use_container_width=True)

            movers = cmp_sub.copy()
            movers["abs_shift"] = movers["rank_diff"].abs()
            st.markdown("**5 Pasangan dengan Pergeseran Peringkat Terbesar**")
            st.dataframe(
                movers.sort_values("abs_shift", ascending=False).head(5)[
                    ["hs_code", "partner", "base_rank", "scen_rank", "rank_diff", "base_score", "scen_score"]
                ],
                use_container_width=True,
                hide_index=True,
                column_config={
                    "hs_code": "HS-4",
                    "partner": "Partner",
                    "base_rank": st.column_config.NumberColumn("Rank Awal", format="#%d"),
                    "scen_rank": st.column_config.NumberColumn("Rank Baru", format="#%d"),
                    "rank_diff": st.column_config.NumberColumn("Selisih Rank", format="%+d"),
                    "base_score": st.column_config.NumberColumn("Skor Awal", format="%.2f"),
                    "scen_score": st.column_config.NumberColumn("Skor Baru", format="%.2f"),
                },
            )

    render_floating_ai()


def format_bubble_html(text):
    lines = str(text).strip().splitlines()
    out = []
    in_list = False
    for raw in lines:
        s = raw.strip()
        if not s:
            if in_list:
                out.append("</ul>")
                in_list = False
            continue
        esc = html.escape(s)
        esc = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", esc)
        if re.match(r"^(\*|-)\s+", esc):
            item = re.sub(r"^(\*|-)\s+", "", esc)
            if not in_list:
                out.append("<ul>")
                in_list = True
            out.append(f"<li>{item}</li>")
        elif re.match(r"^\d+\.\s+", esc):
            item = re.sub(r"^\d+\.\s+", "", esc)
            if not in_list:
                out.append("<ul>")
                in_list = True
            out.append(f"<li>{item}</li>")
        else:
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f"<p>{esc}</p>")
    if in_list:
        out.append("</ul>")
    return "".join(out)


def queue_ai_question(q):
    st.session_state["queued_ai_q"] = q


def prettify_ctx_text(s):
    replacements = [
        ("->", " → "),
        ("total_export_2020_2025=", "Total Ekspor: "),
        ("export=", "Ekspor: "),
        ("avg_export=", "Rata-rata Ekspor: "),
        ("avg_cagr=", "Rata-rata CAGR: "),
        ("CAGR=", "CAGR: "),
        ("pos_yoy=", "YoY Positif: "),
        ("data=", "Kelengkapan: "),
        ("lengkap=", "Lengkap: "),
        ("skor=", "Skor: "),
        ("rank=", "Rank: "),
        ("basis_awal_kecil=", "Basis Awal Kecil: "),
        ("spearman=", "Spearman: "),
        ("top5=", "Top 5: "),
        ("top10=", "Top 10: "),
        ("shift_max=", "Geser Maks: "),
        ("common=", "Pasangan: "),
    ]
    out = str(s)
    for old, new in replacements:
        out = out.replace(old, new)
    return out


def render_context_html(ctx):
    sections = []
    cur_title = "Ringkasan"
    cur_items = []
    hs_summary = None
    for raw in str(ctx).splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("- DAFTAR 30 KODE HS-4 TERPILIH:"):
            hs_summary = line.split(":", 1)[1].strip()
            continue
        if line.endswith(":") and not line.startswith(("-", "*")):
            if cur_items:
                sections.append((cur_title, cur_items))
                cur_items = []
            cur_title = line[:-1]
        else:
            cur_items.append(re.sub(r"^[-*]\s+", "", line))
    if cur_items:
        sections.append((cur_title, cur_items))

    blocks = [
        '<div style="display:flex;flex-wrap:wrap;gap:0.3rem;margin-bottom:0.6rem;">'
        '<span style="font-size:0.64rem;font-weight:600;color:#0F4C5C;background:#E8F0F2;padding:0.15rem 0.48rem;border-radius:999px;">UN Comtrade v1</span>'
        '<span style="font-size:0.64rem;color:#334155;background:#FFFFFF;border:1px solid #E5E2DC;padding:0.15rem 0.48rem;border-radius:999px;">2020–2025</span>'
        '<span style="font-size:0.64rem;color:#334155;background:#FFFFFF;border:1px solid #E5E2DC;padding:0.15rem 0.48rem;border-radius:999px;">30 HS-4 · 5 Partner</span>'
        '<span style="font-size:0.64rem;color:#334155;background:#FFFFFF;border:1px solid #E5E2DC;padding:0.15rem 0.48rem;border-radius:999px;">Nominal USD</span>'
        '</div>'
    ]
    for title, items in sections:
        if title == "CAKUPAN DATASET":
            continue
        rows = []
        for it in items:
            if " | " in it:
                parts = [p.strip() for p in it.split(" | ")]
                head = html.escape(prettify_ctx_text(parts[0]))
                meta = " · ".join(html.escape(prettify_ctx_text(p)) for p in parts[1:])
                rows.append(
                    f'<div style="padding:0.28rem 0;border-bottom:1px solid #EFECE6;">'
                    f'<div style="font-size:0.71rem;font-weight:600;color:#14181F;line-height:1.3;">{head}</div>'
                    f'<div style="font-size:0.65rem;color:#64748B;line-height:1.35;margin-top:1px;">{meta}</div>'
                    f'</div>'
                )
            else:
                rows.append(
                    f'<div style="font-size:0.69rem;color:#334155;padding:0.2rem 0;'
                    f'border-bottom:1px solid #EFECE6;line-height:1.38;">{html.escape(prettify_ctx_text(it))}</div>'
                )
        blocks.append(
            f'<div style="margin-bottom:0.55rem;">'
            f'<div style="font-family:\'IBM Plex Mono\',monospace;font-size:0.62rem;font-weight:600;'
            f'color:#0F4C5C;text-transform:uppercase;letter-spacing:0.06em;margin-bottom:0.16rem;">'
            f'{html.escape(title)}</div>{"".join(rows)}</div>'
        )
    if hs_summary:
        blocks.append(
            f'<details style="margin-top:0.3rem;"><summary style="font-size:0.66rem;color:#0F4C5C;cursor:pointer;font-weight:600;">'
            f'Daftar 30 Kode HS-4 Terpilih</summary>'
            f'<div style="font-size:0.64rem;color:#64748B;line-height:1.45;margin-top:0.25rem;">{html.escape(hs_summary)}</div></details>'
        )
    return (
        '<div style="background:#F8F7F4;border:1px solid #ECE9E2;border-radius:10px;'
        'padding:0.65rem 0.78rem;">' + "".join(blocks) + "</div>"
    )


def clear_ai_chat():
    st.session_state["chat_history"] = []
    st.session_state.pop("queued_ai_q", None)


def render_floating_ai():
    if "chat_history" not in st.session_state:
        st.session_state["chat_history"] = []

    with st.popover("", icon=":material/forum:", help="Tanya Garuda AI"):
        hc1, hc2 = st.columns([4.4, 1], vertical_alignment="top")
        with hc1:
            logo_b64 = get_garuda_b64()
            st.markdown(
                f"""
                <div class="ai-head">
                    <div class="ai-brand">
                        <img class="ai-logo" src="data:image/png;base64,{logo_b64}" alt="Garuda" />
                        <div>
                            <div class="ai-title">Garuda AI</div>
                            <div class="ai-sub">Asisten analitik ekspor</div>
                        </div>
                    </div>
                    <div class="ai-status"><span class="ai-dot"></span>Aktif</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with hc2:
            st.button(
                "",
                key="float_ai_clear",
                icon=":material/refresh:",
                help="Obrolan baru",
                use_container_width=True,
                on_click=clear_ai_chat,
            )

        if not st.session_state["chat_history"] and not st.session_state.get("queued_ai_q"):
            c1, c2 = st.columns(2)
            with c1:
                st.button(
                    "Top 3 prioritas?",
                    key="fq_1",
                    use_container_width=True,
                    on_click=queue_ai_question,
                    args=("Apa 3 kombinasi produk-negara dengan skor prioritas tertinggi dan alasannya?",),
                )
            with c2:
                st.button(
                    "Apa itu CAGR?",
                    key="fq_2",
                    use_container_width=True,
                    on_click=queue_ai_question,
                    args=("Apa itu CAGR dan kenapa dipakai di analisis ekspor ini?",),
                )

        msg_box = st.container(height=270, border=False)

        with st.form("float_ai_form", clear_on_submit=True):
            fc1, fc2 = st.columns([4, 1.25], vertical_alignment="center")
            with fc1:
                typed_q = st.text_input(
                    "Pertanyaan",
                    placeholder="Ketik pertanyaan Anda...",
                    label_visibility="collapsed",
                    max_chars=500,
                )
            with fc2:
                submitted = st.form_submit_button("Kirim", type="primary", use_container_width=True)

        queued_q = st.session_state.pop("queued_ai_q", None)
        prompt = queued_q or (typed_q.strip() if submitted and typed_q.strip() else None)
        if prompt:
            prior_history = list(st.session_state["chat_history"])
            st.session_state["chat_history"].append({"role": "user", "content": prompt})
            ctx = build_context(prompt) if needs_trade_data(prompt) else ""
            with msg_box:
                with st.spinner("Menjawab..."):
                    ans, err = ask_gemini(prompt, context=ctx, history=prior_history)
            if err:
                st.session_state["chat_history"].append(
                    {"role": "assistant", "content": f"Maaf, terjadi kendala: {err}", "context": ctx}
                )
            else:
                st.session_state["chat_history"].append(
                    {"role": "assistant", "content": ans, "context": ctx}
                )

        with msg_box:
            if not st.session_state["chat_history"]:
                st.markdown(
                    '<div class="ai-welcome">'
                    '<div class="ai-welcome-kicker">UN Comtrade · 2020–2025</div>'
                    '<div class="ai-welcome-title">Ada yang bisa saya bantu?</div>'
                    '<div class="ai-welcome-desc">'
                    'Semua angka dirujuk langsung dari database perdagangan aktual. '
                    'Anda juga bisa menanyakan konsep analitik atau obrolan umum.'
                    '</div>'
                    '<div class="ai-chips">'
                    '<span class="ai-chip">Top 5 &amp; Skor</span>'
                    '<span class="ai-chip">Tren HS-4</span>'
                    '<span class="ai-chip">Klaster ML</span>'
                    '<span class="ai-chip">Uji Sensitivitas</span>'
                    '</div>'
                    '</div>',
                    unsafe_allow_html=True,
                )
            else:
                bubbles = []
                for msg in st.session_state["chat_history"]:
                    role_cls = "user" if msg["role"] == "user" else "ai"
                    safe_txt = format_bubble_html(msg["content"])
                    bubbles.append(f'<div class="msg-row {role_cls}"><div class="bubble {role_cls}">{safe_txt}</div></div>')
                st.markdown('<div class="chat-wrap">' + "".join(bubbles) + "</div>", unsafe_allow_html=True)
                last_ctx = next(
                    (m.get("context") for m in reversed(st.session_state["chat_history"]) if m.get("context")),
                    None,
                )
                if last_ctx:
                    with st.expander("Lihat data rujukan (terstruktur)"):
                        with st.container(height=185, border=False):
                            st.markdown(render_context_html(last_ctx), unsafe_allow_html=True)


if __name__ == "__main__":
    main()
