"""Visual system: glass surfaces over a soft wash, rounded geometry, light + dark modes.

Everything is driven by CSS variables so one toggle restyles the whole app, including Streamlit's own widgets.
"""
import html as _html

import pandas as pd
import streamlit as st

from core.util import money, nice_date

PALETTES = {
    "light": {
        "bg": "#ECEEF2", "wash1": "rgba(255,176,128,.30)", "wash2": "rgba(124,146,255,.26)", "wash3": "rgba(255,255,255,.95)",
        "glass": "rgba(255,255,255,.60)", "glass-strong": "rgba(255,255,255,.86)", "glass-edge": "rgba(255,255,255,.90)",
        "hairline": "rgba(17,18,20,.08)", "hairline-2": "rgba(17,18,20,.05)",
        "shadow": "0 1px 0 rgba(255,255,255,.9) inset, 0 12px 32px -14px rgba(20,24,40,.20), 0 2px 6px rgba(20,24,40,.04)",
        "shadow-sm": "0 1px 0 rgba(255,255,255,.9) inset, 0 4px 14px -6px rgba(20,24,40,.16)",
        "ink": "#111214", "ink-2": "#5B5E66", "ink-3": "#8B8F98", "btn": "#111214", "btn-ink": "#FFFFFF", "btn-hover": "#2A2C31",
        "field": "rgba(255,255,255,.72)", "menu": "rgba(255,255,255,.96)", "nav-active": "rgba(17,18,20,.06)", "sidebar": "rgba(255,255,255,.55)",
        "ok": "#127A49", "ok-bg": "rgba(18,122,73,.10)", "warn": "#9E5700", "warn-bg": "rgba(214,135,0,.13)",
        "bad": "#B42318", "bad-bg": "rgba(180,35,24,.10)", "neutral": "#5B5E66", "neutral-bg": "rgba(91,94,102,.10)",
        "row-hold": "rgba(214,135,0,.07)", "row-warn": "rgba(214,135,0,.035)", "rail": "rgba(17,18,20,.10)", "node": "#FFFFFF",
        "chart-bar": "#2B2D33", "code": "rgba(17,18,20,.04)",
    },
    "dark": {
        "bg": "#0B0C0F", "wash1": "rgba(112,92,255,.20)", "wash2": "rgba(255,122,92,.12)", "wash3": "rgba(80,160,255,.08)",
        "glass": "rgba(30,31,37,.58)", "glass-strong": "rgba(42,43,50,.82)", "glass-edge": "rgba(255,255,255,.09)",
        "hairline": "rgba(255,255,255,.09)", "hairline-2": "rgba(255,255,255,.05)",
        "shadow": "0 1px 0 rgba(255,255,255,.06) inset, 0 20px 40px -22px rgba(0,0,0,.75)",
        "shadow-sm": "0 1px 0 rgba(255,255,255,.07) inset, 0 6px 18px -8px rgba(0,0,0,.6)",
        "ink": "#F3F4F6", "ink-2": "#A4A7AF", "ink-3": "#71747C", "btn": "#F3F4F6", "btn-ink": "#0B0C0F", "btn-hover": "#FFFFFF",
        "field": "rgba(255,255,255,.06)", "menu": "rgba(32,33,39,.98)", "nav-active": "rgba(255,255,255,.08)", "sidebar": "rgba(18,19,23,.62)",
        "ok": "#3DD68C", "ok-bg": "rgba(61,214,140,.12)", "warn": "#F4B544", "warn-bg": "rgba(244,181,68,.13)",
        "bad": "#FF7B72", "bad-bg": "rgba(255,123,114,.13)", "neutral": "#A4A7AF", "neutral-bg": "rgba(164,167,175,.12)",
        "row-hold": "rgba(244,181,68,.07)", "row-warn": "rgba(244,181,68,.035)", "rail": "rgba(255,255,255,.12)", "node": "#17181D",
        "chart-bar": "#D9DBE0", "code": "rgba(255,255,255,.04)",
    },
}
STATUS = {"APPROVE": ("ok", "✓", "Approved"), "HOLD": ("warn", "!", "Needs Attention"),
          "REJECT": ("bad", "✕", "Rejected"), "NEW": ("neutral", "•", "Not processed")}


def mode():
    return "dark" if st.session_state.get("dark") else "light"


def color(name):
    return PALETTES[mode()][name]


CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Geist:wght@400;500;600;700&display=swap');
:root { __VARS__ --r-lg: 20px; --r-md: 14px; --r-sm: 10px; --blur: blur(22px) saturate(170%); }

html, body, .stApp, .stMarkdown, p, li, label, input, textarea, button, h1, h2, h3, h4, table {
  font-family: 'Geist', -apple-system, 'SF Pro Text', 'Segoe UI', sans-serif !important; }
.stApp {
  background:
    radial-gradient(900px 600px at 12% -8%, var(--wash1), transparent 60%),
    radial-gradient(800px 640px at 96% 8%, var(--wash2), transparent 62%),
    radial-gradient(700px 500px at 60% 110%, var(--wash3), transparent 60%),
    var(--bg) !important;
  background-attachment: fixed !important; color: var(--ink); }
header[data-testid="stHeader"] { background: transparent !important; }
[data-testid="stToolbar"], [data-testid="stDecoration"], [data-testid="stHeaderActionElements"], footer { display: none !important; }
.block-container { padding-top: 2.2rem; padding-bottom: 4rem; max-width: 1320px; }

/* text colours for both modes */
.stApp h1, .stApp h2, .stApp h3, .stApp h4, [data-testid="stMarkdownContainer"], [data-testid="stWidgetLabel"],
[data-testid="stWidgetLabel"] p, .stApp label, [data-testid="stRadioOption"] p, [data-testid="stCheckbox"] p,
[data-testid="stExpander"] summary, [data-testid="stExpander"] summary p { color: var(--ink) !important; }
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p { color: var(--ink-3) !important; }
h1 { font-size: 1.85rem !important; font-weight: 650 !important; letter-spacing: -0.025em; margin-bottom: .15rem !important; }
h2 { font-size: 1.2rem !important; font-weight: 600 !important; letter-spacing: -0.01em; }
h3 { font-size: 1rem !important; font-weight: 600 !important; }
.num { font-variant-numeric: tabular-nums; }
.muted { color: var(--ink-2) !important; } .faint { color: var(--ink-3) !important; } .ink { color: var(--ink) !important; }
.lede { color: var(--ink-2); font-size: .96rem; margin: 0 0 1.3rem 0; max-width: 72ch; line-height: 1.55; }

/* sidebar: frosted panel */
[data-testid="stSidebar"] { background: var(--sidebar) !important; backdrop-filter: var(--blur); -webkit-backdrop-filter: var(--blur);
  border-right: 1px solid var(--hairline) !important; }
[data-testid="stSidebar"] > div { background: transparent !important; }
[data-testid="stSidebarHeader"] { padding-top: 1.1rem; }
[data-testid="stNavSectionHeader"], [data-testid="stNavSectionHeader"] * { color: var(--ink-3) !important; font-size: .74rem !important; font-weight: 500 !important; }
[data-testid="stSidebarNavLink"] { border-radius: 12px !important; padding: .42rem .7rem !important; margin: 1px 0; transition: background .15s; }
[data-testid="stSidebarNavLink"] span { color: var(--ink-2) !important; }
[data-testid="stSidebarNavLink"]:hover { background: var(--nav-active) !important; }
[data-testid="stSidebarNavLink"][aria-current="page"] { background: var(--glass-strong) !important; box-shadow: var(--shadow-sm); }
[data-testid="stSidebarNavLink"][aria-current="page"] span { color: var(--ink) !important; font-weight: 600; }
[data-testid="stSidebarNavSeparator"] { border-color: var(--hairline) !important; }
[data-testid="stSidebarCollapseButton"] span, [data-testid="stExpandSidebarButton"] span { color: var(--ink-2) !important; }

/* glass surfaces */
.card, .kpi, [class*="st-key-glass"], [data-testid="stExpander"] details, .tablewrap {
  background: var(--glass) !important; backdrop-filter: var(--blur); -webkit-backdrop-filter: var(--blur);
  border: 1px solid var(--glass-edge) !important; box-shadow: var(--shadow); border-radius: var(--r-lg) !important; }
.card { padding: 1.15rem 1.3rem; margin-bottom: .95rem; }
.card.tight { padding: .85rem 1.05rem; border-radius: var(--r-md) !important; }
[class*="st-key-glass"] { padding: 1rem 1.2rem !important; }
.section-title { font-weight: 600; font-size: .95rem; margin: 0 0 .7rem 0; color: var(--ink); }

/* buttons */
.stButton button, .stDownloadButton button, .stLinkButton a, [data-testid="stPopoverButton"], [data-testid="stFormSubmitButton"] > button {
  border-radius: var(--r-md) !important; min-height: 2.5rem; font-weight: 550 !important; padding: .4rem .8rem !important; white-space: nowrap;
  background: var(--glass-strong) !important; color: var(--ink) !important; border: 1px solid var(--hairline) !important;
  box-shadow: var(--shadow-sm); transition: transform .12s ease, background .15s, border-color .15s; }
.stButton button [data-testid="stMarkdownContainer"], .stButton button p, .stDownloadButton button [data-testid="stMarkdownContainer"],
.stDownloadButton button p, .stLinkButton a [data-testid="stMarkdownContainer"], .stLinkButton a p,
[data-testid="stPopoverButton"] [data-testid="stMarkdownContainer"], [data-testid="stPopoverButton"] p,
[data-testid="stPills"] button [data-testid="stMarkdownContainer"], .stButton button [data-testid="stIconMaterial"] { color: inherit !important; }
.stButton button:hover, .stDownloadButton button:hover, [data-testid="stPopoverButton"]:hover { border-color: var(--ink-3) !important; }
.stButton button:active { transform: scale(.98); }
.stButton button[kind="primary"], [data-testid="stBaseButton-primary"], [data-testid="stFormSubmitButton"] > button[kind="primary"] {
  background: var(--btn) !important; color: var(--btn-ink) !important; border-color: transparent !important; }
.stButton button[kind="primary"]:hover, [data-testid="stBaseButton-primary"]:hover { background: var(--btn-hover) !important; color: var(--btn-ink) !important; }
.stButton button:disabled, .stButton button:disabled:hover { opacity: 1; background: var(--glass) !important; color: var(--ink-3) !important;
  border-color: var(--hairline-2) !important; box-shadow: none; cursor: default; }
.stButton button:focus-visible { outline: 2px solid var(--ink) !important; outline-offset: 2px; }

/* the one round icon button: light/dark */
.st-key-theme_toggle button { width: 2.5rem !important; min-width: 2.5rem; height: 2.5rem; padding: 0 !important; border-radius: 999px !important; }

/* tabs as a segmented control (Streamlit 1.68 markup: role=tablist / stTab) */
[data-testid="stTabs"] [role="tablist"] { display: inline-flex !important; width: auto !important; gap: 4px; padding: 4px; border-radius: 999px;
  background: var(--glass); border: 1px solid var(--glass-edge) !important; backdrop-filter: var(--blur); box-shadow: var(--shadow-sm); }
[data-testid="stTabs"] [role="tablist"]::after, [data-testid="stTabs"] [role="tablist"]::before { display: none !important; }
[data-testid="stTab"] { padding: .45rem 1.05rem !important; border-radius: 999px !important; margin: 0 !important; border: 0 !important;
  transition: background .15s; }
[data-testid="stTab"]:hover { background: var(--nav-active); }
[data-testid="stTab"] [data-testid="stMarkdownContainer"], [data-testid="stTab"] p { color: var(--ink-2) !important; font-weight: 550; }
[data-testid="stTab"][aria-selected="true"] { background: var(--glass-strong) !important; box-shadow: var(--shadow-sm); }
[data-testid="stTab"][aria-selected="true"] [data-testid="stMarkdownContainer"], [data-testid="stTab"][aria-selected="true"] p { color: var(--ink) !important; }
[data-testid="stTabs"] .react-aria-SelectionIndicator { display: none !important; }
[data-testid="stTabs"] [role="tabpanel"] { padding-top: .9rem; }

/* inputs, selects, menus */
[data-baseweb="input"], [data-baseweb="base-input"], [data-baseweb="select"] > div, [data-baseweb="textarea"],
[data-testid="stTextInputRootElement"], [data-testid="stTextInputRootElement"] > div, [data-testid="stNumberInputContainer"],
[data-testid="stNumberInputContainer"] > div, [data-testid="stSelectbox"] div[data-baseweb="select"] > div {
  background-color: var(--field) !important; border-color: var(--hairline) !important; border-radius: var(--r-md) !important; }
[data-testid="stTextInputField"], [data-testid="stNumberInputField"], [data-baseweb="base-input"] input {
  background-color: transparent !important; color: var(--ink) !important; }
[data-testid="stSelectbox"] [role="group"] { background-color: var(--field) !important; border: 1px solid var(--hairline) !important;
  border-radius: var(--r-md) !important; box-shadow: none !important; }
[data-testid="stSelectbox"] [role="group"]:focus-within { border-color: var(--ink-3) !important; }
[data-testid="stSelectbox"] input { color: var(--ink) !important; background: transparent !important; }
[role="listbox"] { background: var(--menu) !important; border-radius: var(--r-md) !important; border: 1px solid var(--hairline) !important;
  box-shadow: var(--shadow) !important; padding: 4px !important; }
[role="listbox"] [role="option"] { color: var(--ink) !important; border-radius: 10px !important; background: transparent; }
[role="listbox"] [role="option"] * { color: var(--ink) !important; }
[role="listbox"] [role="option"][data-focused], [role="listbox"] [role="option"]:hover, [role="listbox"] [role="option"][aria-selected="true"] {
  background: var(--nav-active) !important; }
[data-testid="stSelectbox"] svg, [data-baseweb="select"] svg { color: var(--ink-2) !important; fill: var(--ink-2) !important; }
[data-baseweb="input"] input, [data-baseweb="textarea"] textarea, [data-baseweb="select"] div, [data-baseweb="select"] span { color: var(--ink) !important; }
input::placeholder, textarea::placeholder { color: var(--ink-3) !important; }
[data-testid="stNumberInput"] button { background: transparent !important; color: var(--ink-2) !important; }
[data-baseweb="popover"] > div, [data-baseweb="popover"] ul, [data-testid="stPopoverBody"] {
  background: var(--menu) !important; border-radius: var(--r-md) !important; border: 1px solid var(--hairline) !important; }
[data-baseweb="popover"] li, [data-baseweb="popover"] li * { color: var(--ink) !important; }
[data-baseweb="popover"] li:hover, [data-baseweb="popover"] li[aria-selected="true"] { background: var(--nav-active) !important; }
[data-testid="stFileUploaderDropzone"] { background: var(--field) !important; border-radius: var(--r-md) !important; border: 1px dashed var(--hairline) !important; }
[data-testid="stFileUploaderDropzone"] * { color: var(--ink-2) !important; }
[data-testid="stExpander"] details { overflow: hidden; }
[data-testid="stExpander"] summary:hover { background: var(--nav-active); }
[data-testid="stTooltipIcon"] svg, [data-testid="stTooltipHoverTarget"] svg { color: var(--ink-3) !important; }
[data-testid="stSliderThumbValue"], [data-testid="stSliderTickBar"] * { color: var(--ink-2) !important; }
[data-testid="stPills"] button { border-radius: 999px !important; background: var(--glass) !important; color: var(--ink-2) !important; border: 1px solid var(--hairline) !important; }
[data-testid="stPills"] button[kind="pillsActive"], [data-testid="stPills"] button[aria-checked="true"] {
  background: var(--btn) !important; color: var(--btn-ink) !important; border-color: transparent !important; }
[data-testid="stPills"] button p { color: inherit !important; }
[data-testid="stImage"] img { border-radius: var(--r-md); box-shadow: var(--shadow); }
[data-testid="stToast"] { background: var(--menu) !important; color: var(--ink) !important; border-radius: var(--r-md) !important; }

/* status pill */
.pill { display: inline-flex; align-items: center; gap: .38rem; border-radius: 999px; padding: .2rem .7rem .2rem .45rem;
  font-size: .8rem; font-weight: 600; white-space: nowrap; line-height: 1.35; }
.pill .ic { display: inline-grid; place-items: center; width: 1.1rem; height: 1.1rem; border-radius: 50%; color: var(--node); font-size: .66rem; font-weight: 800; }
.s-ok { color: var(--ok) !important; background: var(--ok-bg); } .s-ok .ic { background: var(--ok); }
.s-warn { color: var(--warn) !important; background: var(--warn-bg); } .s-warn .ic { background: var(--warn); }
.s-bad { color: var(--bad) !important; background: var(--bad-bg); } .s-bad .ic { background: var(--bad); }
.s-neutral { color: var(--neutral) !important; background: var(--neutral-bg); } .s-neutral .ic { background: var(--neutral); }

/* case header */
.case-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 1.5rem; }
.case-head .vendor { font-size: 1.5rem; font-weight: 650; letter-spacing: -0.02em; margin: .35rem 0 .25rem 0; color: var(--ink); }
.case-head .meta { color: var(--ink-2); font-size: .9rem; }
.case-head .meta b { color: var(--ink); font-weight: 550; }
.case-head .amount { font-size: 1.9rem; font-weight: 650; letter-spacing: -0.03em; text-align: right; font-variant-numeric: tabular-nums; color: var(--ink); }
.case-head .sub { color: var(--ink-3); font-size: .8rem; text-align: right; line-height: 1.5; }
.case-head .sub b { color: var(--ink); }

/* decision banner */
.banner { border-radius: var(--r-lg); padding: 1.05rem 1.3rem; margin-bottom: .95rem; border: 1px solid var(--glass-edge);
  backdrop-filter: var(--blur); box-shadow: var(--shadow); position: relative; overflow: hidden; }
.banner::before { content: ""; position: absolute; left: 0; top: 0; bottom: 0; width: 4px; }
.banner.s-ok::before { background: var(--ok); } .banner.s-warn::before { background: var(--warn); } .banner.s-bad::before { background: var(--bad); }
.banner .h { font-size: 1.1rem; font-weight: 620; margin: 0 0 .2rem 0; color: var(--ink); }
.banner .next { font-size: .92rem; margin-top: .35rem; color: var(--ink); }
.banner .next .muted { font-size: .86rem; }
.reason { display: grid; grid-template-columns: 1.5rem 1fr; gap: .65rem; padding: .8rem 0; border-top: 1px solid var(--hairline-2); }
.reason:first-child { border-top: 0; padding-top: .2rem; } .reason:last-child { padding-bottom: .1rem; }
.reason .dot { width: 1.3rem; height: 1.3rem; border-radius: 50%; display: grid; place-items: center; color: var(--node); font-size: .7rem; font-weight: 800; margin-top: .1rem; }
.dot.reject { background: var(--bad); } .dot.hold, .dot.warn { background: var(--warn); } .dot.info { background: var(--neutral); }
.reason .t { font-weight: 600; font-size: .93rem; color: var(--ink); }
.reason .d { color: var(--ink-2); font-size: .88rem; margin-top: .15rem; line-height: 1.55; }
.reason .a { font-size: .86rem; margin-top: .4rem; color: var(--ink); }
.reason .a span { color: var(--ink-3); }

/* the live timeline: the one bold element */
.tl { position: relative; }
.tl .rail { position: absolute; left: 13px; top: 14px; bottom: 14px; width: 2px; background: var(--rail); border-radius: 2px; }
.tl .fill { position: absolute; left: 13px; top: 14px; width: 2px; border-radius: 2px;
  background: linear-gradient(180deg, #FF9F43 0%, #FF5E62 55%, #8E5CF7 100%); box-shadow: 0 0 12px rgba(255,94,98,.45); transition: height .45s ease; }
.st { position: relative; display: grid; grid-template-columns: 28px 1fr auto; gap: .85rem; padding: .55rem 0; align-items: start; }
.st .node { width: 28px; height: 28px; border-radius: 50%; display: grid; place-items: center; font-size: .78rem; font-weight: 800;
  background: var(--node); border: 2px solid var(--rail); color: var(--ink-3); z-index: 1; }
.st .ttl { font-weight: 600; font-size: .93rem; color: var(--ink); line-height: 1.3; margin-top: .2rem; }
.st .sum { color: var(--ink-2); font-size: .86rem; line-height: 1.45; margin-top: .1rem; }
.st .ms { color: var(--ink-3); font-size: .75rem; font-variant-numeric: tabular-nums; margin-top: .3rem; }
.st.pending .ttl { color: var(--ink-3); font-weight: 500; }
.st.skip .ttl { color: var(--ink-3); } .st.skip .node { border-style: dashed; }
.st.pass .node { background: var(--ok); border-color: var(--ok); color: var(--node); }
.st.info .node { border-color: var(--ink); color: var(--ink); }
.st.warn .node { border-color: var(--warn); color: var(--warn); }
.st.hold .node { background: var(--warn); border-color: var(--warn); color: var(--node); }
.st.reject .node, .st.error .node { background: var(--bad); border-color: var(--bad); color: var(--node); }
.st.running .node { border: 0; background: conic-gradient(#FF9F43, #FF5E62, #8E5CF7, #FF9F43); animation: spin 1s linear infinite;
  box-shadow: 0 0 16px rgba(255,94,98,.5); }
.st.running .node::after { content: ""; width: 20px; height: 20px; border-radius: 50%; background: var(--node); position: absolute; }
.st.running .ttl::after { content: " …"; color: var(--ink-3); }
@keyframes spin { to { transform: rotate(360deg); } }
@media (prefers-reduced-motion: reduce) { .st.running .node { animation: none; } .tl .fill { transition: none; } }
.st details { margin-top: .25rem; }
.st summary { cursor: pointer; color: var(--ink-3); font-size: .8rem; list-style: none; width: fit-content; }
.st summary::-webkit-details-marker { display: none; }
.st summary::before { content: "Show evidence"; text-decoration: underline; text-underline-offset: 3px; }
.st details[open] summary::before { content: "Hide evidence"; }
.st ul { margin: .4rem 0 0 1rem; padding: 0; color: var(--ink-2); font-size: .82rem; }
.st li { margin: .15rem 0; }

/* tables */
.tablewrap { overflow: auto; padding: .2rem .25rem; }
table.t { width: 100%; border-collapse: collapse; font-size: .86rem; color: var(--ink); }
table.t th { text-align: left; font-weight: 500; color: var(--ink-3); padding: .6rem .7rem; border-bottom: 1px solid var(--hairline) !important;
  white-space: nowrap; position: sticky; top: 0; background: var(--glass-strong); backdrop-filter: var(--blur); z-index: 1; }
table.t { border: 0 !important; margin: 0 !important; }
table.t th, table.t td { border-left: 0 !important; border-right: 0 !important; border-top: 0 !important; }
table.t td { padding: .6rem .7rem; border-bottom: 1px solid var(--hairline-2) !important; vertical-align: top; background: transparent; }
table.t tr:last-child td { border-bottom: 0; }
table.t td.r, table.t th.r { text-align: right; font-variant-numeric: tabular-nums; }
table.t tr.hold td { background: var(--row-hold); } table.t tr.warn td { background: var(--row-warn); }
.tag { display: inline-block; font-size: .75rem; padding: .12rem .55rem; border-radius: 999px; background: var(--neutral-bg); color: var(--ink-2); white-space: nowrap; }
.tag.hold, .tag.warn { background: var(--warn-bg); color: var(--warn); } .tag.pass { background: var(--ok-bg); color: var(--ok); }
.tag.reject { background: var(--bad-bg); color: var(--bad); }
pre.code { background: var(--code); color: var(--ink-2); border-radius: var(--r-md); padding: .9rem 1rem; font-size: .78rem; overflow: auto; max-height: 420px; }

/* lists, kpis, email */
.isub { font-weight: 560; font-size: .92rem; color: var(--ink); }
.ifrom { color: var(--ink-3); font-size: .82rem; }
.kpi { padding: 1rem 1.1rem; height: 100%; min-height: 8.2rem; }
.kpi .v { font-size: 1.75rem; font-weight: 650; letter-spacing: -0.03em; font-variant-numeric: tabular-nums; color: var(--ink); }
.kpi .l { color: var(--ink-2); font-size: .84rem; margin-top: .1rem; }
.kpi .s { color: var(--ink-3); font-size: .76rem; margin-top: .2rem; }
.email { white-space: pre-wrap; font-size: .87rem; line-height: 1.6; background: var(--code); border: 1px solid var(--hairline-2);
  border-radius: var(--r-md); padding: 1rem 1.1rem; color: var(--ink); }
.agent { display: flex; gap: .55rem; align-items: center; font-size: .82rem; color: var(--ink-2); }
.agent b { color: var(--ink); }
.agent .av { width: 22px; height: 22px; border-radius: 50%; background: linear-gradient(135deg, #FF9F43, #FF5E62 55%, #8E5CF7);
  box-shadow: 0 0 0 3px var(--glass-strong), 0 0 14px rgba(255,94,98,.45); }
.empty { padding: 2.2rem 1.5rem; color: var(--ink-2); }
.empty b { color: var(--ink); display: block; font-size: 1.05rem; margin-bottom: .3rem; }
.rowline { border-top: 1px solid var(--hairline-2); margin: .1rem 0; }
</style>
"""


def inject():
    pal = PALETTES[mode()]
    st.markdown(CSS.replace("__VARS__", " ".join(f"--{k}: {v};" for k, v in pal.items())), unsafe_allow_html=True)


def esc(s):
    return _html.escape(str(s if s is not None else ""))


def H(s):
    """Collapse indentation so markdown never treats HTML as a code block."""
    return "".join(line.strip() for line in s.splitlines())


def pill(status, label=None):
    cls, ic, lab = STATUS.get(status, STATUS["NEW"])
    return f'<span class="pill s-{cls}"><span class="ic">{ic}</span>{esc(label or lab)}</span>'


def status_of(run):
    """Final status incl. human review."""
    if not run or not run.get("decision"):
        return "NEW", None
    if run.get("review_action"):
        return run["final_status"], ("Approved by reviewer" if run["final_status"] == "APPROVE" else "Rejected by reviewer")
    return run["decision"], None


NODE_ICON = {"pass": "✓", "info": "•", "warn": "!", "hold": "!", "reject": "✕", "error": "✕", "skip": "–", "pending": "", "running": ""}


def timeline(stages, show_details=True):
    done = sum(1 for s in stages if s["status"] not in ("pending", "running"))
    n = len(stages)
    pct = 0 if done == 0 else min(100, (done - (1 if done == n else 0.5)) / (n - 1) * 100)
    rows = []
    for s in stages:
        stt = s["status"]
        det = ""
        if show_details and s.get("details") and stt not in ("pending", "running"):
            det = "<details><summary></summary><ul>" + "".join(f"<li>{esc(d)}</li>" for d in s["details"]) + "</ul></details>"
        ms = f'<div class="ms">{s["ms"] / 1000:.1f}s</div>' if s.get("ms") and stt not in ("pending", "running", "skip") and s["ms"] >= 100 else ""
        rows.append(f'<div class="st {stt}"><div class="node">{NODE_ICON.get(stt, "")}</div>'
                    f'<div><div class="ttl">{esc(s["title"])}</div>'
                    f'{"<div class=sum>" + esc(s["summary"]) + "</div>" if s.get("summary") and stt != "pending" else ""}{det}</div>{ms}</div>')
    return H(f'<div class="tl"><div class="rail"></div><div class="fill" style="height:calc({pct:.0f}% - {pct * 0.28:.0f}px)"></div>{"".join(rows)}</div>')


def case_header(run, live=False):
    ex = run.get("payload", {}).get("extraction") or {}
    status, override = status_of(run)
    inv = run.get("invoice_number") or ex.get("invoice_number")
    po = run.get("po_number")
    po_note = {"inferred": " (inferred)", "printed (not checked)": "", "chosen by reviewer": " (chosen by reviewer)"}.get(run.get("po_how") or "", "")
    meta = [f'Invoice <b>{esc(inv) if inv else "no number"}</b>']
    if run.get("invoice_date"):
        meta.append(f'dated <b>{esc(nice_date(run["invoice_date"]))}</b>')
    if po:
        meta.append(f'against <b>{esc(po)}</b>{po_note}')
    p = run.get("payload") or {}
    credit = p.get("document_type") == "credit_note"
    cur = run.get("currency") or "INR"
    right = "" if live else f'<div class="amount">{"−" if credit else ""}{esc(money(run.get("total"), cur))}</div>'
    if live:
        sub = ""
    elif credit:
        sub = f'{esc(cur)} credit note'
    elif p.get("tds"):
        sub = f'{esc(cur)} incl. tax<br>Net payable after TDS: <b>{esc(money(p.get("net_payable"), cur))}</b>'
    else:
        sub = f'{esc(cur)} incl. tax'
    pill_html = "" if live else pill(status, override)
    if credit:
        meta[0] = meta[0].replace("Invoice ", "Credit note ", 1)
    return H(f'''<div class="card"><div class="case-head"><div>{pill_html}
      <div class="vendor">{esc(run.get("vendor_name") or "Reading invoice")}</div>
      <div class="meta">{", ".join(meta)}</div>
      <div class="meta faint" style="margin-top:.25rem">{esc(run.get("filename"))}{" · case " + esc(run["id"]) if run.get("id") and not live else ""}</div></div>
      <div>{right}<div class="sub">{sub}</div></div></div></div>''')


def banner(run):
    p = run["payload"]
    status, override = status_of(run)
    cls = STATUS[status][0]
    blockers = [r for r in p["reasons"] if r["severity"] in ("reject", "hold")]
    notes = [r for r in p["reasons"] if r["severity"] in ("warn", "info")]
    if run.get("review_action"):
        nxt = f'Reviewed {esc(nice_date(run["reviewed_at"][:10]))}: “{esc(run.get("review_note") or "no note")}”'
    elif status == "APPROVE":
        nxt = ("Approved with a note (see below). No one needs to touch it." if any(r["severity"] == "warn" for r in p["reasons"])
               else "Every check passed. No one needs to touch it.")
    elif status == "HOLD":
        nxt = (f'<b>Next step:</b> {esc(blockers[0]["action"])}' if blockers else "") + \
              (f'<div style="margin-top:.4rem"><span class="muted">Routed to</span> <b>{esc(p["assignee"])}</b></div>' if p.get("assignee") else "")
    else:
        nxt = f'<b>Next step:</b> {esc(blockers[0]["action"])}' if blockers else ""
    items = []
    for i, r in enumerate(blockers + notes):
        sev = r["severity"]
        ic = {"reject": "✕", "hold": "!", "warn": "!", "info": "i"}[sev]
        act = f'<div class="a"><span>What to do:</span> {esc(r["action"])}</div>' if r["action"] and sev in ("hold", "reject") and i > 0 else ""
        items.append(f'<div class="reason"><div class="dot {sev}">{ic}</div><div><div class="t">{esc(r["title"])}</div>'
                     f'<div class="d">{esc(r["detail"])}</div>{act}</div></div>')
    reasons_html = f'<div class="card">{"".join(items)}</div>' if items else ""
    return H(f'''<div class="banner s-{cls}" style="color:inherit"><div class="h">{esc(run["headline"])}</div>
      <div class="next">{nxt}</div></div>{reasons_html}''')


def line_table(lines, currency):
    if not lines:
        return '<div class="muted">No line comparison: the invoice was stopped before matching.</div>'
    goods = any(l.get("received") is not None for l in lines)
    head = ("<tr><th>Item</th><th class=r>Billed qty</th><th class=r>Ordered</th><th class=r>Billed before</th>" +
            ("<th class=r>Received</th>" if goods else "") +
            "<th class=r>Rate (excl. tax)</th><th class=r>PO rate</th><th class=r>Diff.</th><th>Result</th></tr>")
    rows = []
    for l in lines:
        if not l.get("sku"):
            rows.append(f'<tr class="hold"><td>{esc(l["description"])}</td><td class=r>{l["qty"]:,.0f}</td><td colspan=7>{esc(l["note"])}</td></tr>')
            continue
        tag = {"pass": "pass", "warn": "warn", "hold": "hold"}[l["status"]]
        rec = "—" if l.get("received") is None else f'{l["received"]:,.0f}'
        rows.append(
            f'<tr class="{l["status"]}"><td>{esc(l["description"])}<div class="faint" style="font-size:.75rem">{esc(l["sku"])}, {esc(l.get("po") or "PO")} line {l["po_line"]}</div></td>'
            f'<td class=r>{l["qty"]:,.0f}</td><td class=r>{l["ordered"]:,.0f}</td><td class=r>{l["billed_before"]:,.0f}</td>' +
            (f'<td class=r>{rec}</td>' if goods else "") +
            f'<td class=r>{esc(money(l["unit_price_excl"], currency))}</td><td class=r>{esc(money(l["unit_price_po"], currency))}</td>'
            f'<td class=r>{l["variance_pct"]:+.1f}%</td><td><span class="tag {tag}">{esc(l["note"])}</span></td></tr>')
    return H(f'<div class="tablewrap"><table class="t">{head}{"".join(rows)}</table></div>')


def table(df: pd.DataFrame, max_height=None, right=()):
    """Themed HTML table (works in both modes, unlike the canvas data grid)."""
    if df is None or df.empty:
        return '<div class="muted">Nothing to show.</div>'
    num = set(right) | {c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])}
    acr = {"Gstin": "GSTIN", "Ifsc": "IFSC", "Pan": "PAN", "Po": "PO", "Grn": "GRN", "Sku": "SKU", "Tds": "TDS", "Hsn": "HSN", "Gst": "GST", "Id": "ID"}

    def nice(c):
        if not ("_" in str(c) or str(c).islower()):
            return c
        return " ".join(acr.get(w.capitalize(), w if i else w.capitalize()) for i, w in enumerate(str(c).replace("_pct", "_%").split("_")))
    head = "".join(f"<th class={'r' if c in num else ''}>{esc(nice(c))}</th>" for c in df.columns)

    def cell(v):
        if v is None or (isinstance(v, float) and v != v):
            return ""
        if isinstance(v, float):
            return f"{v:,.2f}".rstrip("0").rstrip(".") if v % 1 else f"{v:,.0f}"
        return esc(v)
    body = "".join("<tr>" + "".join(f"<td class={'r' if c in num else ''}>{cell(v)}</td>" for c, v in zip(df.columns, row)) + "</tr>"
                   for row in df.itertuples(index=False))
    style = f' style="max-height:{max_height}px"' if max_height else ""
    return H(f'<div class="tablewrap"{style}><table class="t"><tr>{head}</tr>{body}</table></div>')


def kpi(value, label, sub=""):
    return H(f'<div class="kpi"><div class="v">{esc(value)}</div><div class="l">{esc(label)}</div>{"<div class=s>" + esc(sub) + "</div>" if sub else ""}</div>')
