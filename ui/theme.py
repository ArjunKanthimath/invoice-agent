"""Visual system v3: frosted glass over soft light, one indigo-violet accent, Outfit + Geist Mono, line icons.

Everything is driven by CSS variables so one toggle restyles the whole app, including Streamlit's own widgets.
Fonts are bundled in /static/fonts (served by Streamlit), so they load even when Google Fonts can't.
"""
import html as _html

import pandas as pd
import streamlit as st

from core.util import money, nice_date

# ----------------------------------------------------------------------------- palettes
PALETTES = {
    "light": {
        "bg": "#ECEEF3", "orb1": "rgba(118,96,255,.26)", "orb2": "rgba(255,150,200,.20)", "orb3": "rgba(110,200,255,.20)",
        "glass": "rgba(255,255,255,.56)", "glass-strong": "rgba(255,255,255,.84)", "glass-edge": "rgba(255,255,255,.95)",
        "hairline": "rgba(16,18,27,.08)", "hairline-2": "rgba(16,18,27,.05)",
        "shadow": "0 1px 0 rgba(255,255,255,.95) inset, 0 0 0 1px rgba(16,18,27,.035), 0 18px 40px -20px rgba(30,34,70,.28)",
        "shadow-sm": "0 1px 0 rgba(255,255,255,.95) inset, 0 0 0 1px rgba(16,18,27,.04), 0 6px 16px -8px rgba(30,34,70,.22)",
        "ink": "#0F1117", "ink-2": "#4B5060", "ink-3": "#8A8F9D", "btn": "#0F1117", "btn-ink": "#FFFFFF", "btn-hover": "#272A35",
        "accent": "#6E56F8", "accent-2": "#B07CFF", "accent-soft": "rgba(110,86,248,.11)", "accent-glow": "rgba(110,86,248,.35)",
        "field": "rgba(255,255,255,.78)", "menu": "rgba(255,255,255,.94)",
        "nav-active": "#0F1117", "nav-active-ink": "#FFFFFF", "nav-hover": "rgba(16,18,27,.05)",
        "ok": "#0B9467", "ok-bg": "rgba(11,148,103,.10)", "warn": "#E2580B", "warn-bg": "rgba(226,88,11,.10)",
        "bad": "#E0434A", "bad-bg": "rgba(224,67,74,.10)", "neutral": "#5A6070", "neutral-bg": "rgba(90,96,112,.08)",
        "row-hold": "rgba(226,88,11,.05)", "rail": "rgba(16,18,27,.10)", "node": "#FFFFFF", "tick-off": "rgba(16,18,27,.12)",
        "chart-bar": "#6E56F8", "code": "rgba(16,18,27,.035)",
    },
    "dark": {
        "bg": "#07080B", "orb1": "rgba(110,86,248,.30)", "orb2": "rgba(236,72,153,.13)", "orb3": "rgba(56,189,248,.10)",
        "glass": "rgba(24,25,33,.52)", "glass-strong": "rgba(40,42,54,.70)", "glass-edge": "rgba(255,255,255,.08)",
        "hairline": "rgba(255,255,255,.08)", "hairline-2": "rgba(255,255,255,.05)",
        "shadow": "0 1px 0 rgba(255,255,255,.07) inset, 0 0 0 1px rgba(255,255,255,.03), 0 26px 50px -26px rgba(0,0,0,.85)",
        "shadow-sm": "0 1px 0 rgba(255,255,255,.08) inset, 0 8px 20px -10px rgba(0,0,0,.7)",
        "ink": "#F4F5F8", "ink-2": "#A7ACB9", "ink-3": "#6E7381", "btn": "#F4F5F8", "btn-ink": "#07080B", "btn-hover": "#FFFFFF",
        "accent": "#8C7CFF", "accent-2": "#C49BFF", "accent-soft": "rgba(140,124,255,.16)", "accent-glow": "rgba(140,124,255,.50)",
        "field": "rgba(255,255,255,.05)", "menu": "rgba(28,29,37,.97)",
        "nav-active": "rgba(255,255,255,.08)", "nav-active-ink": "#FFFFFF", "nav-hover": "rgba(255,255,255,.05)",
        "ok": "#3DD9A0", "ok-bg": "rgba(61,217,160,.12)", "warn": "#FF9A55", "warn-bg": "rgba(255,154,85,.13)",
        "bad": "#FF6B70", "bad-bg": "rgba(255,107,112,.13)", "neutral": "#A7ACB9", "neutral-bg": "rgba(167,172,185,.10)",
        "row-hold": "rgba(255,154,85,.05)", "rail": "rgba(255,255,255,.10)", "node": "#14151C", "tick-off": "rgba(255,255,255,.14)",
        "chart-bar": "#8C7CFF", "code": "rgba(255,255,255,.035)",
    },
}
STATUS = {"APPROVE": ("ok", "check", "Approved"), "HOLD": ("warn", "alert", "Needs Attention"),
          "REJECT": ("bad", "x", "Rejected"), "NEW": ("neutral", "dot", "Not processed")}

# ----------------------------------------------------------------------------- line icons (Lucide-style, 1.75 stroke)
ICONS = {
    "check": '<path d="M20 6 9 17l-5-5"/>',
    "x": '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
    "alert": '<path d="M12 8v5"/><path d="M12 16.5h.01"/><circle cx="12" cy="12" r="9.2"/>',
    "dot": '<circle cx="12" cy="12" r="3.2" fill="currentColor" stroke="none"/>',
    "info": '<circle cx="12" cy="12" r="9.2"/><path d="M12 16v-4.5"/><path d="M12 8h.01"/>',
    "octagon": '<polygon points="7.86 2 16.14 2 22 7.86 22 16.14 16.14 22 7.86 22 2 16.14 2 7.86 7.86 2"/><path d="m15 9-6 6"/><path d="m9 9 6 6"/>',
    "triangle": '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/><path d="M12 9v4"/><path d="M12 17h.01"/>',
    "inbox": '<polyline points="22 12 16 12 14 15 10 15 8 12 2 12"/><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/>',
    "zap": '<path d="M4 14a1 1 0 0 1-.78-1.63l9.9-10.2a.5.5 0 0 1 .86.46l-1.92 6.02A1 1 0 0 0 13 10h7a1 1 0 0 1 .78 1.63l-9.9 10.2a.5.5 0 0 1-.86-.46l1.92-6.02A1 1 0 0 0 11 14z"/>',
    "flag": '<path d="M4 15s1-1 4-1 5 2 8 2 4-1 4-1V3s-1 1-4 1-5-2-8-2-4 1-4 1z"/><line x1="4" x2="4" y1="22" y2="15"/>',
    "ban": '<circle cx="12" cy="12" r="9.2"/><path d="m5.6 5.6 12.8 12.8"/>',
    "wallet": '<path d="M19 7V5a2 2 0 0 0-2-2H5a2 2 0 0 0 0 4h15a1 1 0 0 1 1 1v4h-3a2 2 0 0 0 0 4h3a1 1 0 0 0 1-1v-2a1 1 0 0 0-1-1"/><path d="M3 5v14a2 2 0 0 0 2 2h15a1 1 0 0 0 1-1v-4"/>',
    "paperclip": '<path d="m21.44 11.05-9.19 9.19a6 6 0 0 1-8.49-8.49l8.57-8.57A4 4 0 1 1 18 8.84l-8.59 8.57a2 2 0 0 1-2.83-2.83l8.49-8.48"/>',
    "sparkle": '<path d="M9.94 15.5A2 2 0 0 0 8.5 14.06l-6.14-1.58a.5.5 0 0 1 0-.96L8.5 9.94A2 2 0 0 0 9.94 8.5l1.58-6.14a.5.5 0 0 1 .96 0L14.06 8.5a2 2 0 0 0 1.44 1.44l6.14 1.58a.5.5 0 0 1 0 .96L15.5 14.06a2 2 0 0 0-1.44 1.44l-1.58 6.14a.5.5 0 0 1-.96 0z"/>',
    "user": '<circle cx="12" cy="8" r="4.5"/><path d="M20 21a8 8 0 0 0-16 0"/>',
    "mail": '<rect width="20" height="16" x="2" y="4" rx="3"/><path d="m22 7-8.97 5.7a1.94 1.94 0 0 1-2.06 0L2 7"/>',
    "file": '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/><path d="M16 13H8"/><path d="M16 17H8"/>',
    "clock": '<circle cx="12" cy="12" r="9.2"/><path d="M12 7v5l3 2"/>',
    "route": '<circle cx="6" cy="19" r="3"/><path d="M9 19h8.5a3.5 3.5 0 0 0 0-7h-11a3.5 3.5 0 0 1 0-7H15"/><circle cx="18" cy="5" r="3"/>',
}


def icon(name, size=16, cls=""):
    return (f'<svg class="ico {cls}" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{ICONS[name]}</svg>')


def mode():
    return "dark" if st.session_state.get("dark") else "light"


def color(name):
    return PALETTES[mode()][name]


CSS = """
<style>
@font-face { font-family: 'Outfit'; font-style: normal; font-weight: 100 900; font-display: swap;
  src: url('app/static/fonts/outfit-latin-wght-normal.woff2') format('woff2');
  unicode-range: U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD; }
@font-face { font-family: 'Outfit'; font-style: normal; font-weight: 100 900; font-display: swap;
  src: url('app/static/fonts/outfit-latin-ext-wght-normal.woff2') format('woff2');
  unicode-range: U+0100-02BA, U+02BD-02C5, U+02C7-02CC, U+02CE-02D7, U+02DD-02FF, U+0304, U+0308, U+0329, U+1D00-1DBF, U+1E00-1E9F, U+1EF2-1EFF, U+2020, U+20A0-20AB, U+20AD-20C0, U+2113, U+2C60-2C7F, U+A720-A7FF; }
@font-face { font-family: 'Outfit'; font-weight: 300 450; src: url('app/static/fonts/rupee-400.woff2') format('woff2'); unicode-range: U+20B9; }
@font-face { font-family: 'Outfit'; font-weight: 451 550; src: url('app/static/fonts/rupee-500.woff2') format('woff2'); unicode-range: U+20B9; }
@font-face { font-family: 'Outfit'; font-weight: 551 650; src: url('app/static/fonts/rupee-600.woff2') format('woff2'); unicode-range: U+20B9; }
@font-face { font-family: 'Outfit'; font-weight: 651 900; src: url('app/static/fonts/rupee-700.woff2') format('woff2'); unicode-range: U+20B9; }
@font-face { font-family: 'Geist Mono'; font-weight: 400; font-display: swap; src: url('app/static/fonts/geist-mono-latin-400-normal.woff2') format('woff2'); }
@font-face { font-family: 'Geist Mono'; font-weight: 500; font-display: swap; src: url('app/static/fonts/geist-mono-latin-500-normal.woff2') format('woff2'); }
@font-face { font-family: 'Geist Mono'; font-weight: 600; font-display: swap; src: url('app/static/fonts/geist-mono-latin-600-normal.woff2') format('woff2'); }

:root { __VARS__ --r-xl: 26px; --r-lg: 20px; --r-md: 14px; --r-sm: 10px;
  --blur: blur(28px) saturate(180%); --sans: 'Outfit', -apple-system, 'SF Pro Text', 'Segoe UI', sans-serif;
  --mono: 'Geist Mono', ui-monospace, 'SF Mono', Menlo, monospace; }

html, body, .stApp, .stMarkdown, p, li, label, input, textarea, button, h1, h2, h3, h4, table, [data-testid="stMarkdownContainer"] {
  font-family: var(--sans) !important; font-feature-settings: "ss01", "cv11"; }
.mono, .mono *, table.t td.r, .ms { font-family: var(--mono) !important; font-feature-settings: "zero" 0, "tnum" 1; letter-spacing: -0.01em; }
.stApp {
  background:
    radial-gradient(42vw 42vw at 8% -6%, var(--orb1), transparent 62%),
    radial-gradient(38vw 38vw at 102% 18%, var(--orb2), transparent 62%),
    radial-gradient(46vw 40vw at 55% 112%, var(--orb3), transparent 60%),
    var(--bg) !important;
  background-attachment: fixed !important; color: var(--ink); }
header[data-testid="stHeader"] { background: transparent !important; }
[data-testid="stToolbarActions"], [data-testid="stMainMenu"], [data-testid="stAppDeployButton"], [data-testid="stStatusWidget"] ~ *,
[data-testid="stDecoration"], [data-testid="stHeaderActionElements"], footer { display: none !important; }
[data-testid="stExpandSidebarButton"], header [data-testid="stToolbar"] button { color: var(--ink) !important; background: var(--glass-strong) !important;
  border: 1px solid var(--glass-edge) !important; border-radius: 999px !important; box-shadow: var(--shadow-sm); backdrop-filter: var(--blur); }
.block-container { padding-top: 2.4rem; padding-bottom: 4rem; max-width: 1320px; }
::selection { background: var(--accent-soft); }

/* type scale */
.stApp h1, .stApp h2, .stApp h3, .stApp h4, [data-testid="stMarkdownContainer"], [data-testid="stWidgetLabel"],
[data-testid="stWidgetLabel"] p, .stApp label, [data-testid="stRadioOption"] p, [data-testid="stCheckbox"] p,
[data-testid="stExpander"] summary, [data-testid="stExpander"] summary p { color: var(--ink) !important; }
[data-testid="stWidgetLabel"] p { font-weight: 500 !important; font-size: .88rem !important; color: var(--ink-2) !important; }
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p { color: var(--ink-3) !important; }
h1 { font-size: 2.25rem !important; font-weight: 600 !important; letter-spacing: -0.035em; line-height: 1.1 !important; margin-bottom: .35rem !important; }
h2 { font-size: 1.3rem !important; font-weight: 600 !important; letter-spacing: -0.02em; }
h3 { font-size: 1.05rem !important; font-weight: 600 !important; }
.muted { color: var(--ink-2) !important; } .faint { color: var(--ink-3) !important; } .ink { color: var(--ink) !important; }
.lede { color: var(--ink-2); font-size: 1.02rem; font-weight: 400; margin: 0 0 1.5rem 0; max-width: 68ch; line-height: 1.55; }
.section-title { display: flex; align-items: center; gap: .5rem; font-weight: 600; font-size: 1.02rem; letter-spacing: -0.01em;
  margin: 0 0 .75rem 0; color: var(--ink); }
.section-title .ico { color: var(--ink-3); }
.ico { flex: none; vertical-align: -0.15em; }

/* floating frosted sidebar */
[data-testid="stSidebar"] { background: transparent !important; border-right: 0 !important; box-shadow: none !important; }
[data-testid="stSidebar"] > div:first-child { background: var(--glass) !important; backdrop-filter: var(--blur); -webkit-backdrop-filter: var(--blur);
  margin: 12px 0 12px 12px; width: calc(100% - 12px) !important; height: calc(100vh - 24px) !important; border-radius: var(--r-xl); border: 1px solid var(--glass-edge);
  box-shadow: var(--shadow); overflow: hidden auto; }
[data-testid="stSidebar"] > div:nth-child(2), [data-testid="stSidebar"] > div:nth-child(2) * { background: transparent !important; border-color: transparent !important; box-shadow: none !important; }
[data-testid="stSidebar"] > div:nth-child(2)::before, [data-testid="stSidebar"] > div:nth-child(2)::after { display: none !important; }
[data-testid="stSidebarHeader"] { padding: 1.2rem 1rem .4rem 1.1rem; }
[data-testid="stSidebarNav"] { padding: 0 .55rem; }
[data-testid="stNavSectionHeader"], [data-testid="stNavSectionHeader"] * { color: var(--ink-3) !important; font-size: .74rem !important;
  font-weight: 500 !important; font-family: var(--mono) !important; letter-spacing: .02em; }
[data-testid="stSidebarNavLink"] { border-radius: 999px !important; padding: .5rem .85rem !important; margin: 2px 0; position: relative;
  transition: background .18s ease, transform .18s ease; }
[data-testid="stSidebarNavLink"] span, [data-testid="stSidebarNavLink"] p, [data-testid="stSidebarNavLink"] [data-testid="stMarkdownContainer"] {
  color: var(--ink-2) !important; font-weight: 500; font-size: .95rem; }
[data-testid="stSidebarNavLink"]:hover { background: var(--nav-hover) !important; }
[data-testid="stSidebarNavLink"][aria-current="page"] { background: var(--nav-active) !important; box-shadow: var(--shadow-sm); }
[data-testid="stSidebarNavLink"][aria-current="page"] span, [data-testid="stSidebarNavLink"][aria-current="page"] p,
[data-testid="stSidebarNavLink"][aria-current="page"] [data-testid="stMarkdownContainer"] { color: var(--nav-active-ink) !important; font-weight: 600; }
[data-testid="stSidebarNavLink"][aria-current="page"]::after { content: ""; position: absolute; right: 12px; top: 50%; width: 6px; height: 6px;
  margin-top: -3px; border-radius: 50%; background: var(--accent-2); box-shadow: 0 0 10px 2px var(--accent-glow); }
[data-testid="stSidebarNavSeparator"] { border-color: var(--hairline) !important; }
[data-testid="stSidebarCollapseButton"] span, [data-testid="stExpandSidebarButton"] span { color: var(--ink-3) !important; }
[data-testid="stSidebarUserContent"] { padding: .4rem 1.1rem 1.2rem 1.1rem; }

/* glass surfaces */
.card, .kpi, [class*="st-key-glass"], [data-testid="stExpander"] details, .tablewrap, .banner {
  background: var(--glass) !important; backdrop-filter: var(--blur); -webkit-backdrop-filter: var(--blur);
  border: 1px solid var(--glass-edge) !important; box-shadow: var(--shadow); border-radius: var(--r-xl) !important; }
.card { padding: 1.3rem 1.45rem; margin-bottom: 1rem; }
.card.tight { padding: .95rem 1.15rem; border-radius: var(--r-lg) !important; }
[class*="st-key-glass"] { padding: 1.15rem 1.35rem !important; }

/* buttons: pills */
.stButton button, .stDownloadButton button, .stLinkButton a, [data-testid="stPopoverButton"], [data-testid="stFormSubmitButton"] > button {
  border-radius: 999px !important; min-height: 2.6rem; font-weight: 500 !important; padding: .45rem 1.1rem !important; white-space: nowrap;
  background: var(--glass-strong) !important; color: var(--ink) !important; border: 1px solid var(--hairline) !important;
  box-shadow: var(--shadow-sm); backdrop-filter: var(--blur); transition: transform .14s ease, background .18s, border-color .18s, box-shadow .18s; }
.stButton button [data-testid="stMarkdownContainer"], .stButton button p, .stDownloadButton button [data-testid="stMarkdownContainer"],
.stDownloadButton button p, .stLinkButton a [data-testid="stMarkdownContainer"], .stLinkButton a p,
[data-testid="stPopoverButton"] [data-testid="stMarkdownContainer"], [data-testid="stPopoverButton"] p,
.stButton button [data-testid="stIconMaterial"] { color: inherit !important; font-weight: inherit !important; }
.stButton button:hover, .stDownloadButton button:hover, [data-testid="stPopoverButton"]:hover { border-color: var(--ink-3) !important; transform: translateY(-1px); }
.stButton button:active { transform: translateY(0) scale(.98); }
.stButton button[kind="primary"], [data-testid="stBaseButton-primary"], [data-testid="stFormSubmitButton"] > button[kind="primary"] {
  background: var(--btn) !important; color: var(--btn-ink) !important; border-color: transparent !important;
  box-shadow: 0 8px 20px -10px var(--accent-glow), var(--shadow-sm); }
.stButton button[kind="primary"]:hover, [data-testid="stBaseButton-primary"]:hover { background: var(--btn-hover) !important; color: var(--btn-ink) !important; }
.stButton button:disabled, .stButton button:disabled:hover { opacity: 1; background: var(--glass) !important; color: var(--ink-3) !important;
  border-color: var(--hairline-2) !important; box-shadow: none; transform: none; cursor: default; }
.stButton button:focus-visible { outline: 2px solid var(--accent) !important; outline-offset: 2px; }
.st-key-theme_toggle button { width: 2.6rem !important; min-width: 2.6rem; height: 2.6rem; padding: 0 !important; }

/* liquid-glass tab bar */
[data-testid="stTabs"] [role="tablist"] { display: inline-flex !important; width: auto !important; gap: 2px; padding: 5px; border-radius: 999px;
  background: var(--glass); border: 1px solid var(--glass-edge) !important; backdrop-filter: var(--blur); box-shadow: var(--shadow-sm); }
[data-testid="stTabs"] [role="tablist"]::after, [data-testid="stTabs"] [role="tablist"]::before { display: none !important; }
[data-testid="stTab"] { padding: .5rem 1.15rem !important; border-radius: 999px !important; margin: 0 !important; border: 0 !important; transition: background .18s; }
[data-testid="stTab"]:hover { background: var(--nav-hover); }
[data-testid="stTab"] [data-testid="stMarkdownContainer"], [data-testid="stTab"] p { color: var(--ink-2) !important; font-weight: 500 !important; }
[data-testid="stTab"][aria-selected="true"] { background: var(--nav-active) !important; box-shadow: var(--shadow-sm); }
[data-testid="stTab"][aria-selected="true"] [data-testid="stMarkdownContainer"], [data-testid="stTab"][aria-selected="true"] p { color: var(--nav-active-ink) !important; }
[data-testid="stTabs"] .react-aria-SelectionIndicator { display: none !important; }
[data-testid="stTabs"] [role="tabpanel"] { padding-top: 1rem; }

/* inputs, selects, menus */
[data-baseweb="input"], [data-baseweb="base-input"], [data-baseweb="select"] > div, [data-baseweb="textarea"],
[data-testid="stTextInputRootElement"], [data-testid="stTextInputRootElement"] > div, [data-testid="stNumberInputContainer"],
[data-testid="stNumberInputContainer"] > div, [data-testid="stSelectbox"] div[data-baseweb="select"] > div, [data-testid="stSelectbox"] [role="group"] {
  background-color: var(--field) !important; border: 1px solid var(--hairline) !important; border-radius: var(--r-md) !important; box-shadow: none !important; }
[data-testid="stSelectbox"] [role="group"]:focus-within, [data-testid="stTextInputRootElement"]:focus-within { border-color: var(--accent) !important;
  box-shadow: 0 0 0 4px var(--accent-soft) !important; }
[data-testid="stTextInputField"], [data-testid="stNumberInputField"], [data-baseweb="base-input"] input, [data-testid="stSelectbox"] input {
  background-color: transparent !important; color: var(--ink) !important; font-family: var(--sans) !important; }
input::placeholder, textarea::placeholder { color: var(--ink-3) !important; }
[data-testid="stSelectbox"] svg, [data-baseweb="select"] svg { color: var(--ink-2) !important; fill: var(--ink-2) !important; }
[data-testid="stNumberInput"] button { background: transparent !important; color: var(--ink-2) !important; border: 0 !important; box-shadow: none !important; }
[role="listbox"], [data-baseweb="popover"] > div, [data-baseweb="popover"] ul, [data-testid="stPopoverBody"] {
  background: var(--menu) !important; backdrop-filter: var(--blur); border-radius: var(--r-lg) !important; border: 1px solid var(--hairline) !important;
  box-shadow: var(--shadow) !important; }
[role="listbox"] { padding: 5px !important; }
[role="listbox"] [role="option"], [data-baseweb="popover"] li { color: var(--ink) !important; border-radius: 12px !important; background: transparent; }
[role="listbox"] [role="option"] *, [data-baseweb="popover"] li * { color: var(--ink) !important; }
[role="listbox"] [role="option"][data-focused], [role="listbox"] [role="option"]:hover, [role="listbox"] [role="option"][aria-selected="true"],
[data-baseweb="popover"] li:hover { background: var(--nav-hover) !important; }
[data-testid="stFileUploaderDropzone"] { background: var(--field) !important; border-radius: var(--r-lg) !important; border: 1.5px dashed var(--hairline) !important; }
[data-testid="stFileUploaderDropzone"] * { color: var(--ink-2) !important; }
[data-testid="stExpander"] details { overflow: hidden; border-radius: var(--r-lg) !important; }
[data-testid="stExpander"] summary:hover { background: var(--nav-hover); }
[data-testid="stTooltipIcon"] svg, [data-testid="stTooltipHoverTarget"] svg { color: var(--ink-3) !important; }
[data-testid="stSliderThumbValue"], [data-testid="stSliderTickBar"] * { color: var(--ink-2) !important; font-family: var(--mono) !important; }
[data-testid="stButtonGroup"] button[data-variant="pills"] { border-radius: 999px !important; background: var(--glass) !important;
  color: var(--ink-2) !important; border: 1px solid var(--hairline) !important; box-shadow: none !important; font-weight: 500; }
[data-testid="stButtonGroup"] button[data-variant="pills"]:hover { border-color: var(--ink-3) !important; color: var(--ink) !important; }
[data-testid="stButtonGroup"] button[data-variant="pills"][aria-checked="true"] { background: var(--nav-active) !important;
  color: var(--nav-active-ink) !important; border-color: transparent !important; box-shadow: var(--shadow-sm) !important; }
[data-testid="stButtonGroup"] button[data-variant="pills"] * { color: inherit !important; }
[data-testid="stTooltipContent"] { background: var(--menu) !important; color: var(--ink) !important; border: 1px solid var(--hairline);
  border-radius: 12px !important; box-shadow: var(--shadow-sm); backdrop-filter: var(--blur); }
[data-testid="stTooltipContent"] * { color: var(--ink) !important; }
[data-testid="stImage"] img { border-radius: var(--r-lg); box-shadow: var(--shadow); }
[data-testid="stToast"] { background: var(--menu) !important; color: var(--ink) !important; border-radius: var(--r-lg) !important; backdrop-filter: var(--blur); }
[data-testid="stProgress"] > div > div { background: var(--hairline) !important; border-radius: 999px; }
[data-testid="stProgress"] [role="progressbar"] > div > div { background: linear-gradient(90deg, var(--accent), var(--accent-2)) !important; }
[data-testid="stCheckbox"] label span:first-child { border-radius: 6px !important; }

/* status pill */
.pill { display: inline-flex; align-items: center; gap: .35rem; border-radius: 999px; padding: .22rem .72rem .22rem .5rem;
  font-size: .8rem; font-weight: 600; white-space: nowrap; line-height: 1.3; letter-spacing: -0.005em; }
.pill .ico { stroke-width: 2.4; }
.s-ok { color: var(--ok) !important; background: var(--ok-bg); } .s-warn { color: var(--warn) !important; background: var(--warn-bg); }
.s-bad { color: var(--bad) !important; background: var(--bad-bg); } .s-neutral { color: var(--neutral) !important; background: var(--neutral-bg); }

/* icon chips */
.chip { display: inline-grid; place-items: center; flex: none; width: 2.1rem; height: 2.1rem; border-radius: 12px; }
.chip.lg { width: 2.6rem; height: 2.6rem; border-radius: 14px; }
.chip.ok { color: var(--ok); background: var(--ok-bg); } .chip.warn { color: var(--warn); background: var(--warn-bg); }
.chip.bad { color: var(--bad); background: var(--bad-bg); } .chip.neutral { color: var(--ink-2); background: var(--neutral-bg); }
.chip.accent { color: var(--accent); background: var(--accent-soft); }
.chip.glass { color: var(--ink); background: var(--glass-strong); border: 1px solid var(--glass-edge); box-shadow: var(--shadow-sm); }

/* case header */
.case-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 1.5rem; }
.case-head .left { display: flex; gap: 1rem; align-items: flex-start; }
.monogram { width: 3.1rem; height: 3.1rem; border-radius: 16px; display: grid; place-items: center; flex: none; font-weight: 600; font-size: 1.15rem;
  color: #fff; background: linear-gradient(135deg, var(--accent), var(--accent-2)); box-shadow: 0 10px 24px -12px var(--accent-glow); margin-top: .15rem; }
.case-head .vendor { font-size: 1.6rem; font-weight: 600; letter-spacing: -0.03em; margin: .4rem 0 .25rem 0; color: var(--ink); line-height: 1.15; }
.case-head .meta { color: var(--ink-2); font-size: .92rem; }
.case-head .meta b { color: var(--ink); font-weight: 500; font-family: var(--mono); font-size: .86rem; }
.case-head .file { color: var(--ink-3); font-size: .8rem; font-family: var(--mono); margin-top: .3rem; }
.case-head .amount { font-size: 2.1rem; font-weight: 600; letter-spacing: -0.04em; text-align: right; color: var(--ink); line-height: 1.1; }
.case-head .sub { color: var(--ink-3); font-size: .8rem; text-align: right; line-height: 1.6; margin-top: .25rem; }
.case-head .sub b { color: var(--ink); font-weight: 600; }

/* decision banner: neutral glass, colour only as glow + chip */
.banner { padding: 1.15rem 1.4rem; margin-bottom: 1rem; position: relative; overflow: hidden; display: flex; gap: 1rem; align-items: flex-start; }
.banner::before { content: ""; position: absolute; inset: 0; pointer-events: none; opacity: .9; }
.banner.s-ok::before { background: radial-gradient(60% 140% at 0% 0%, var(--ok-bg), transparent 70%); }
.banner.s-warn::before { background: radial-gradient(60% 140% at 0% 0%, var(--warn-bg), transparent 70%); }
.banner.s-bad::before { background: radial-gradient(60% 140% at 0% 0%, var(--bad-bg), transparent 70%); }
.banner > * { position: relative; }
.banner .h { font-size: 1.15rem; font-weight: 600; letter-spacing: -0.015em; margin: .1rem 0 .2rem 0; color: var(--ink); }
.banner .next { font-size: .94rem; margin-top: .2rem; color: var(--ink-2); line-height: 1.55; }
.banner .next b { color: var(--ink); font-weight: 600; }
.route { display: inline-flex; align-items: center; gap: .4rem; margin-top: .6rem; font-size: .84rem; color: var(--ink-2);
  padding: .25rem .7rem .25rem .55rem; border-radius: 999px; background: var(--glass-strong); border: 1px solid var(--hairline); }
.route b { color: var(--ink); font-weight: 600; }
.reason { display: grid; grid-template-columns: 2.1rem 1fr; gap: .85rem; padding: .95rem 0; border-top: 1px dashed var(--hairline); }
.reason:first-child { border-top: 0; padding-top: .1rem; } .reason:last-child { padding-bottom: .05rem; }
.reason .t { font-weight: 600; font-size: .96rem; color: var(--ink); letter-spacing: -0.01em; margin-top: .3rem; }
.reason .d { color: var(--ink-2); font-size: .9rem; margin-top: .2rem; line-height: 1.6; }
.reason .a { font-size: .88rem; margin-top: .5rem; color: var(--ink); }
.reason .a span { color: var(--ink-3); }

/* live timeline: the one bold element */
.tl { position: relative; }
.tl .rail { position: absolute; left: 15px; top: 16px; bottom: 16px; width: 2px; background: var(--rail); border-radius: 2px; }
.tl .fill { position: absolute; left: 15px; top: 16px; width: 2px; border-radius: 2px;
  background: linear-gradient(180deg, var(--accent) 0%, var(--accent-2) 55%, #FF8FB1 100%); box-shadow: 0 0 14px var(--accent-glow); transition: height .45s ease; }
.st { position: relative; display: grid; grid-template-columns: 32px 1fr auto; gap: .9rem; padding: .6rem 0; align-items: start; }
.st .node { width: 32px; height: 32px; border-radius: 11px; display: grid; place-items: center; background: var(--node);
  border: 1.5px solid var(--rail); color: var(--ink-3); z-index: 1; transition: all .25s ease; }
.st .node .ico { stroke-width: 2.4; }
.st .ttl { font-weight: 600; font-size: .96rem; color: var(--ink); line-height: 1.3; margin-top: .3rem; letter-spacing: -0.01em; }
.st .sum { color: var(--ink-2); font-size: .88rem; line-height: 1.5; margin-top: .12rem; }
.st .ms { color: var(--ink-3); font-size: .74rem; margin-top: .38rem; }
.st.pending .ttl { color: var(--ink-3); font-weight: 500; }
.st.skip .ttl { color: var(--ink-3); } .st.skip .node { border-style: dashed; }
.st.pass .node { background: var(--ok-bg); border-color: transparent; color: var(--ok); }
.st.info .node { background: var(--neutral-bg); border-color: transparent; color: var(--ink-2); }
.st.warn .node { background: var(--warn-bg); border-color: transparent; color: var(--warn); }
.st.hold .node { background: var(--warn); border-color: var(--warn); color: #fff; box-shadow: 0 6px 16px -8px var(--warn); }
.st.reject .node, .st.error .node { background: var(--bad); border-color: var(--bad); color: #fff; box-shadow: 0 6px 16px -8px var(--bad); }
.st.running .node { border: 0; background: conic-gradient(from 0deg, var(--accent), var(--accent-2), #FF8FB1, var(--accent));
  animation: spin 1.1s linear infinite; box-shadow: 0 0 18px var(--accent-glow); }
.st.running .node::after { content: ""; width: 24px; height: 24px; border-radius: 8px; background: var(--node); position: absolute; }
.st.running .ttl::after { content: " …"; color: var(--ink-3); }
@keyframes spin { to { transform: rotate(360deg); } }
@media (prefers-reduced-motion: reduce) { .st.running .node { animation: none; } .tl .fill, .stButton button { transition: none; } }
.st details { margin-top: .3rem; }
.st summary { cursor: pointer; color: var(--accent); font-size: .8rem; font-weight: 500; list-style: none; width: fit-content; }
.st summary::-webkit-details-marker { display: none; }
.st summary::before { content: "Show evidence"; }
.st details[open] summary::before { content: "Hide evidence"; }
.st ul { margin: .45rem 0 0 0; padding: .6rem .8rem .6rem 1.6rem; color: var(--ink-2); font-size: .83rem; background: var(--code);
  border-radius: 12px; border: 1px solid var(--hairline-2); }
.st li { margin: .18rem 0; }

/* tables */
.tablewrap { overflow: auto; padding: .35rem .45rem; border-radius: var(--r-lg) !important; }
table.t { width: 100%; border-collapse: collapse; font-size: .88rem; color: var(--ink); border: 0 !important; margin: 0 !important; }
table.t th, table.t td { border-left: 0 !important; border-right: 0 !important; border-top: 0 !important; }
table.t th { text-align: left; font-weight: 500; color: var(--ink-3); padding: .7rem .75rem; border-bottom: 1px dashed var(--hairline) !important;
  white-space: nowrap; position: sticky; top: 0; background: var(--glass-strong); backdrop-filter: var(--blur); z-index: 1;
  font-family: var(--mono) !important; font-size: .76rem; letter-spacing: .01em; }
table.t td { padding: .7rem .75rem; border-bottom: 1px solid var(--hairline-2) !important; vertical-align: top; background: transparent; }
table.t tr:last-child td { border-bottom: 0 !important; }
table.t td.r, table.t th.r { text-align: right; }
table.t td.r { font-size: .84rem; }
table.t tr.hold td { background: var(--row-hold); }
.tag { display: inline-block; font-size: .76rem; font-weight: 500; padding: .16rem .6rem; border-radius: 999px; background: var(--neutral-bg); color: var(--ink-2); white-space: nowrap; }
.tag.hold, .tag.warn { background: var(--warn-bg); color: var(--warn); } .tag.pass { background: var(--ok-bg); color: var(--ok); }
.tag.reject { background: var(--bad-bg); color: var(--bad); }
pre.code { background: var(--code); color: var(--ink-2); border-radius: var(--r-md); padding: 1rem 1.1rem; font-size: .78rem; overflow: auto;
  max-height: 420px; font-family: var(--mono) !important; border: 1px solid var(--hairline-2); }

/* inbox + lists */
.isub { font-weight: 600; font-size: .96rem; color: var(--ink); letter-spacing: -0.01em; }
.ifrom { color: var(--ink-3); font-size: .8rem; display: flex; align-items: center; gap: .35rem; margin-top: .15rem; }
.ifrom .mono { font-size: .74rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }
.ifrom { min-width: 0; } .ifrom > span:first-child { white-space: nowrap; }
.when { white-space: nowrap; color: var(--ink-2); font-size: .8rem; font-family: var(--mono) !important; }
.amt { font-weight: 600; color: var(--ink); font-size: .98rem; letter-spacing: -0.02em; }
.colhead { color: var(--ink-3); font-size: .76rem; font-family: var(--mono) !important; }
[class*="st-key-glass_inbox"] [data-testid="stHorizontalBlock"], [class*="st-key-glass_cases"] [data-testid="stHorizontalBlock"] {
  padding: .55rem 0; border-bottom: 1px dashed var(--hairline); }
[class*="st-key-glass_inbox"] [data-testid="stHorizontalBlock"]:last-of-type, [class*="st-key-glass_cases"] [data-testid="stHorizontalBlock"]:last-of-type { border-bottom: 0; }

/* KPI tiles */
.kpi { padding: 1.1rem 1.2rem 1.15rem; height: 100%; min-height: 9.6rem; display: flex; flex-direction: column; position: relative; overflow: hidden; }
.kpi .top { display: flex; justify-content: space-between; align-items: center; margin-bottom: .9rem; }
.kpi .v.sm { font-size: 1.6rem !important; letter-spacing: -0.035em; white-space: nowrap; }
.kpi .v { font-size: 2.05rem; font-weight: 600; letter-spacing: -0.045em; color: var(--ink); line-height: 1.05; }
.kpi .l { color: var(--ink-2); font-size: .9rem; margin-top: .3rem; font-weight: 500; }
.kpi .s { color: var(--ink-3); font-size: .8rem; margin-top: auto; padding-top: .5rem; }
.kpi.accent { background: linear-gradient(150deg, var(--accent) 0%, var(--accent-2) 100%) !important; border-color: rgba(255,255,255,.25) !important;
  box-shadow: 0 1px 0 rgba(255,255,255,.35) inset, 0 22px 44px -20px var(--accent-glow) !important; }
.kpi.accent .v, .kpi.accent .l, .kpi.accent .s { color: #fff !important; } .kpi.accent .l { opacity: .9; } .kpi.accent .s { opacity: .75; }
.kpi.accent .chip.glass { background: rgba(255,255,255,.2); border-color: rgba(255,255,255,.3); color: #fff; box-shadow: none; }
.ticks { display: flex; gap: 3px; height: 22px; align-items: stretch; margin-top: .75rem; }
.ticks i { flex: 1; border-radius: 2px; background: var(--tick-off); }
.ticks i.on { background: var(--ink); }
.kpi.accent .ticks i { background: rgba(255,255,255,.28); } .kpi.accent .ticks i.on { background: #fff; }

.email { white-space: pre-wrap; font-size: .9rem; line-height: 1.65; background: var(--code); border: 1px solid var(--hairline-2);
  border-radius: var(--r-lg); padding: 1.1rem 1.25rem; color: var(--ink); }
.agent { display: flex; gap: .6rem; align-items: center; font-size: .86rem; color: var(--ink-2); }
.agent b { color: var(--ink); font-weight: 600; }
.agent .av { width: 24px; height: 24px; border-radius: 50%; flex: none; background: conic-gradient(from 200deg, var(--accent), #FF8FB1, var(--accent-2), var(--accent));
  box-shadow: 0 0 0 3px var(--glass-strong), 0 0 16px var(--accent-glow); }
.empty { padding: 2.4rem 1.6rem; color: var(--ink-2); }
.empty b { color: var(--ink); display: block; font-size: 1.1rem; margin-bottom: .35rem; font-weight: 600; }
.kv { display: flex; gap: .45rem; align-items: center; color: var(--ink-2); font-size: .84rem; }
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
    return f'<span class="pill s-{cls}">{icon(ic, 13)}{esc(label or lab)}</span>'


def status_of(run):
    """Final status incl. human review."""
    if not run or not run.get("decision"):
        return "NEW", None
    if run.get("review_action"):
        return run["final_status"], ("Approved by reviewer" if run["final_status"] == "APPROVE" else "Rejected by reviewer")
    return run["decision"], None


NODE_ICON = {"pass": "check", "info": "dot", "warn": "alert", "hold": "alert", "reject": "x", "error": "x", "skip": None, "pending": None, "running": None}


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
        ic = NODE_ICON.get(stt)
        node = icon(ic, 15) if ic else ("–" if stt == "skip" else "")
        rows.append(f'<div class="st {stt}"><div class="node">{node}</div>'
                    f'<div><div class="ttl">{esc(s["title"])}</div>'
                    f'{"<div class=sum>" + esc(s["summary"]) + "</div>" if s.get("summary") and stt != "pending" else ""}{det}</div>{ms}</div>')
    return H(f'<div class="tl"><div class="rail"></div><div class="fill" style="height:calc({pct:.0f}% - {pct * 0.32:.0f}px)"></div>{"".join(rows)}</div>')


def _initials(name):
    words = [w for w in (name or "").replace(".", " ").split() if w[:1].isalpha() and w.lower() not in ("pvt", "ltd", "llp", "inc", "the", "&")]
    return ("".join(w[0] for w in words[:2]) or "?").upper()


def case_header(run, live=False):
    ex = run.get("payload", {}).get("extraction") or {}
    status, override = status_of(run)
    inv = run.get("invoice_number") or ex.get("invoice_number")
    po = run.get("po_number")
    po_note = {"inferred": " (inferred)", "printed (not checked)": "", "chosen by reviewer": " (chosen by reviewer)"}.get(run.get("po_how") or "", "")
    p = run.get("payload") or {}
    credit = p.get("document_type") == "credit_note"
    meta = [f'{"Credit note" if credit else "Invoice"} <b>{esc(inv) if inv else "no number"}</b>']
    if run.get("invoice_date"):
        meta.append(f'dated {esc(nice_date(run["invoice_date"]))}')
    if po:
        meta.append(f'against <b>{esc(po)}</b>{po_note}')
    cur = run.get("currency") or "INR"
    right = "" if live else f'<div class="amount">{"−" if credit else ""}{esc(money(run.get("total"), cur))}</div>'
    if live:
        sub = ""
    elif credit:
        sub = f'{esc(cur)} · credit note'
    elif p.get("tds"):
        sub = f'{esc(cur)} incl. tax<br>Net payable after TDS <b>{esc(money(p.get("net_payable"), cur))}</b>'
    else:
        sub = f'{esc(cur)} incl. tax'
    pill_html = "" if live else pill(status, override)
    name = run.get("vendor_name") or ("Reading invoice" if live else "Unknown sender")
    case = f" · case {esc(run['id'])}" if run.get("id") and not live else ""
    return H(f'''<div class="card"><div class="case-head"><div class="left"><div class="monogram">{esc(_initials(run.get("vendor_name")))}</div>
      <div>{pill_html}<div class="vendor">{esc(name)}</div><div class="meta">{", ".join(meta)}</div>
      <div class="file">{esc(run.get("filename"))}{case}</div></div></div>
      <div>{right}<div class="sub">{sub}</div></div></div></div>''')


def banner(run):
    p = run["payload"]
    status, override = status_of(run)
    cls, ic, _ = STATUS[status]
    blockers = [r for r in p["reasons"] if r["severity"] in ("reject", "hold")]
    notes = [r for r in p["reasons"] if r["severity"] in ("warn", "info")]
    route = ""
    if run.get("review_action"):
        nxt = f'Reviewed {esc(nice_date(run["reviewed_at"][:10]))}: “{esc(run.get("review_note") or "no note")}”'
    elif status == "APPROVE":
        nxt = ("Approved with a note (see below). No one needs to touch it." if any(r["severity"] == "warn" for r in p["reasons"])
               else "Every check passed. No one needs to touch it.")
    else:
        nxt = f'<b>Next step:</b> {esc(blockers[0]["action"])}' if blockers else ""
        if status == "HOLD" and p.get("assignee"):
            route = f'<div class="route">{icon("route", 14)}<span>Routed to</span> <b>{esc(p["assignee"])}</b></div>'
    items = []
    for i, r in enumerate(blockers + notes):
        sev = r["severity"]
        chip_cls, chip_ic = {"reject": ("bad", "octagon"), "hold": ("warn", "triangle"), "warn": ("warn", "alert"), "info": ("neutral", "info")}[sev]
        act = f'<div class="a"><span>What to do:</span> {esc(r["action"])}</div>' if r["action"] and sev in ("hold", "reject") and i > 0 else ""
        items.append(f'<div class="reason"><div class="chip {chip_cls}">{icon(chip_ic, 16)}</div><div><div class="t">{esc(r["title"])}</div>'
                     f'<div class="d">{esc(r["detail"])}</div>{act}</div></div>')
    reasons_html = f'<div class="card">{"".join(items)}</div>' if items else ""
    big = {"ok": "check", "warn": "triangle", "bad": "octagon", "neutral": "info"}[cls]
    return H(f'''<div class="banner s-{cls}"><div class="chip lg {cls}">{icon(big, 20)}</div>
      <div><div class="h">{esc(run["headline"])}</div><div class="next">{nxt}</div>{route}</div></div>{reasons_html}''')


def line_table(lines, currency):
    if not lines:
        return '<div class="muted">No line comparison: the invoice was stopped before matching.</div>'
    goods = any(l.get("received") is not None for l in lines)
    head = ("<tr><th>Item</th><th class=r>Billed qty</th><th class=r>Ordered</th><th class=r>Billed before</th>" +
            ("<th class=r>Received</th>" if goods else "") +
            "<th class=r>Rate excl. tax</th><th class=r>PO rate</th><th class=r>Diff.</th><th>Result</th></tr>")
    rows = []
    for l in lines:
        if not l.get("sku"):
            rows.append(f'<tr class="hold"><td>{esc(l["description"])}</td><td class=r>{l["qty"]:,.0f}</td><td colspan=7>{esc(l["note"])}</td></tr>')
            continue
        tag = {"pass": "pass", "warn": "warn", "hold": "hold"}[l["status"]]
        rec = "—" if l.get("received") is None else f'{l["received"]:,.0f}'
        rows.append(
            f'<tr class="{l["status"]}"><td>{esc(l["description"])}<div class="faint mono" style="font-size:.74rem;margin-top:.15rem">{esc(l["sku"])} · {esc(l.get("po") or "PO")} line {l["po_line"]}</div></td>'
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


def ticks(fraction, n=36):
    on = round(max(0.0, min(1.0, fraction)) * n)
    return '<div class="ticks">' + "".join(f'<i class="{"on" if i < on else ""}"></i>' for i in range(n)) + "</div>"


def kpi(value, label, sub="", ic=None, accent=False, meter=None):
    top = f'<div class="top"><div class="chip glass">{icon(ic, 17)}</div></div>' if ic else ""
    m = ticks(meter) if meter is not None else ""
    return H(f'''<div class="kpi{' accent' if accent else ''}">{top}<div class="v{' sm' if len(str(value)) > 7 else ''}">{esc(value)}</div><div class="l">{esc(label)}</div>
      {m}{"<div class=s>" + esc(sub) + "</div>" if sub else ""}</div>''')
