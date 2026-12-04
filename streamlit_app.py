"""Northpeak Retail - AP Invoice Agent (Zamp ASA case study, PS-1).

Run locally:  streamlit run streamlit_app.py
"""
from pathlib import Path

import streamlit as st

st.set_page_config(page_title="Invoice Agent · Northpeak AP", page_icon=":material/receipt_long:", layout="wide")

from core import store  # noqa: E402
from ui import pages as P  # noqa: E402
from ui.theme import inject  # noqa: E402

inject()

open_attention = sum(1 for r in store.all_runs() if r["decision"] == "HOLD" and not r.get("review_action"))
pages = {
    "inbox": st.Page(P.page_inbox, title="Inbox", icon=":material/inbox:", default=True),
    "attention": st.Page(P.page_attention, title=f"Needs Attention ({open_attention})" if open_attention else "Needs Attention",
                         icon=":material/flag_circle:", url_path="needs-attention"),
    "case": st.Page(P.page_case, title="Cases", icon=":material/receipt_long:", url_path="cases"),
    "dashboard": st.Page(P.page_dashboard, title="Dashboard", icon=":material/space_dashboard:", url_path="dashboard"),
    "procedure": st.Page(P.page_procedure, title="Operating Procedure", icon=":material/fact_check:", url_path="procedure"),
    "records": st.Page(P.page_records, title="Records", icon=":material/database:", url_path="records"),
}
st.session_state.pages = pages

st.logo(str(Path(__file__).parent / "ui" / ("logo_dark.svg" if st.session_state.get("dark") else "logo.svg")), size="large")

nav = st.navigation({"Work": [pages["inbox"], pages["attention"], pages["case"]],
                     "Insights": [pages["dashboard"]],
                     "Setup": [pages["procedure"], pages["records"]]})

with st.sidebar:
    cfg = P.settings()
    a, t = st.columns([4, 1], vertical_alignment="center")
    a.markdown('<div class="agent"><div class="av"></div><div><b>Invoice Agent</b> is on duty</div></div>', unsafe_allow_html=True)
    dark = st.session_state.get("dark", False)
    if t.button("", icon=":material/light_mode:" if dark else ":material/dark_mode:", key="theme_toggle",
                help="Switch to light mode" if dark else "Switch to dark mode"):
        st.session_state.dark = not dark
        st.rerun()
    with st.expander("Settings"):
        opts = ["gemini", "answer_key"]
        st.radio("How invoices are read", opts, index=opts.index(cfg["provider"]), key="mode",
                 format_func=lambda o: {"gemini": "Gemini (live AI)", "answer_key": "Offline test mode (answer key)"}[o],
                 help="Offline test mode uses the dataset's ground truth for the 18 sample invoices, so the rules can be tested without API calls.")
        if P.secret_key():
            st.caption("Gemini key loaded from secrets.")
        else:
            st.text_input("Gemini API key", type="password", key="api_key_widget", placeholder="Paste key and press Enter",
                          on_change=lambda: st.session_state.update(api_key=st.session_state.api_key_widget.strip()))
            if st.session_state.get("api_key"):
                st.caption("✓ Key saved for this session.")
        st.slider("Step pacing for demos (seconds)", 0.0, 1.5, cfg["pace"], 0.1, key="pace",
                  help="Pause between steps so the audience can follow the live run. Set to 0 for full speed.")
        st.caption("Models tried in order: " + ", ".join(cfg["models"]))
        if st.button("Reset demo data", width="stretch", help="Deletes all processed cases. Records and cached AI readings are kept."):
            store.reset()
            st.session_state.pop("case_id", None)
            st.rerun()

nav.run()
