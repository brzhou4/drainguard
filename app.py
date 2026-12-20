"""DrainGuard: which San Francisco storm drains to check first before the next storm.

Run locally:  streamlit run app.py --server.address 0.0.0.0
"""
import streamlit as st

from src.data import data_problem, last_updated_text

st.set_page_config(page_title="DrainGuard", page_icon=":material/water_drop:", layout="wide")

st.markdown("""<style>
@import url('https://fonts.googleapis.com/css2?family=Roboto+Flex:wght@400;500;600;700&family=Roboto+Slab:wght@500;600;700&display=swap');
html, body, p, li, label, input, textarea, button, h1, h2, h3, h4, h5, h6,
[data-testid="stMarkdownContainer"] *:not([data-testid="stIconMaterial"]),
[data-testid="stMetricValue"], [data-testid="stMetricLabel"] *, [data-testid="stCaptionContainer"] *,
[data-testid="stSidebarNavLink"] span:not([data-testid="stIconMaterial"]),
[data-testid="stDataFrame"], [data-baseweb="select"] * {
  font-family: 'Roboto Flex', sans-serif !important;
}
/* sf.gov style: Roboto Slab headings over Roboto Flex body. Two attribute selectors so this beats the body rule above. */
:is(h1, h2, h3, h4), :is(h1, h2, h3, h4) *,
[data-testid] [data-testid] :is(h1, h2, h3, h4), [data-testid] [data-testid] :is(h1, h2, h3, h4) *:not([data-testid="stIconMaterial"]) {
  font-family: 'Roboto Slab', serif !important; font-weight: 600 !important; letter-spacing: -0.005em;
}
h1 { font-weight: 700 !important; }
/* Dark text on the light blue primary buttons: 7:1. Streamlit's default white is only 2.7:1. */
:root { --dg-on-primary: #0E0E10; }
[data-testid="stBaseButton-primary"]:not(:disabled), [data-testid="stBaseLinkButton-primary"],
[data-testid="stBaseButton-primary"]:not(:disabled) *, [data-testid="stBaseLinkButton-primary"] * { color: var(--dg-on-primary) !important; }
/* Filter pills wrap onto new lines instead of running off a narrow screen. */
[data-testid="stButtonGroup"], [data-testid="stButtonGroup"] div { flex-wrap: wrap !important; max-width: 100%; }
</style>""", unsafe_allow_html=True)

pages = [
    st.Page("views/command_center.py", title="Command Center", icon=":material/dashboard:", default=True),
    st.Page("views/volunteer.py", title="Volunteer", icon=":material/volunteer_activism:"),
    st.Page("views/evidence.py", title="Evidence", icon=":material/fact_check:"),
    st.Page("views/flood_calculator.py", title="Flood Calculator", icon=":material/flood:"),
]

# Top navigation (like electionmapsf.com) so the map gets the full width.
page = st.navigation(pages, position="top")
problem = None if page.title == "Flood Calculator" else data_problem()  # the calculator has its own data files
if problem:
    st.error(f"**Data not available.** {problem}. Run `python -m src.build_data` to create it.", icon=":material/error:")
else:
    page.run()

st.divider()
st.caption("DrainGuard is an independent student project using San Francisco open data. It is not affiliated with or "
           "endorsed by the City and County of San Francisco or SFPUC. Report flooding or clogged drains to SF 311.")
st.caption(last_updated_text())
