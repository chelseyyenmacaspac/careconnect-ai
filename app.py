"""CareConnect AI chat screen (Streamlit).

  streamlit run app.py

Built from the v1 "what's next" wireframe: answer cards with a source label, Yes/No "Did this help?",
a "Create a ticket" button, an always-visible "Report an outage" button, a bold privacy banner,
plus a Yes/No card before any automatic fix.
"""
import csv
import time
from pathlib import Path

import streamlit as st

from careconnect import config, llm
from careconnect.graph import CareConnect
from careconnect.tools import hospital_it

FEEDBACK = Path(__file__).parent / "tests" / "feedback.csv"
USERS = {
    "Maria Lopez, RN (nurse, 4 West)": "S-2001",
    "Jordan Kim (unit clerk, 4 West)": "S-2002",
    "Priya Shah (IT analyst)": "S-2003",
    "Dr. Avery Chen (physician, remote)": "S-2004",
    "Riley Nguyen (front desk)": "S-2005",
    "Sam Rivera (patient)": "P-1001",
}
QUICK = {
    "S-2001": ["I can't log in to the EHR", "Staff wifi keeps dropping", "The WOW in room 412 won't turn on"],
    "S-2002": ["My label printer is not working", "My computer is really slow", "Printer is out of toner"],
    "S-2003": ["Show me the open tickets", "Show open P1 tickets", "What's the status of IT-1002?"],
    "S-2004": ["VPN says authentication failed", "I got a new phone and need MFA again", "I got an MFA prompt I didn't start"],
    "S-2005": ["All the check-in kiosks are down", "Front desk printer has a paper jam", "Install a program on my computer"],
    "P-1001": ["I'm locked out of MySunrise", "How do I get on the guest wifi?", "My video visit camera isn't working"],
}

st.set_page_config(page_title="CareConnect AI", page_icon="🏥", layout="centered")
if "bot" not in st.session_state:
    with st.spinner("Starting CareConnect. The first visit after a restart can take about a minute..."):
        st.session_state.bot, st.session_state.chat, st.session_state.msgs = CareConnect(), CareConnect.new_chat(), []
        llm.warm_up()   # load the Ollama model once, so the first real answer isn't the slow one

with st.sidebar:
    st.markdown("### CareConnect AI\nHospital IT help, in plain words.")
    who = st.selectbox("Signed in as (demo users)", list(USERS))
    user = USERS[who]
    if st.session_state.get("last_user") != user:   # switching users starts a fresh chat
        st.session_state.last_user = user
        st.session_state.chat, st.session_state.msgs = CareConnect.new_chat(), []
    show_trace = st.toggle("Show how it decided (demo)", value=True)
    if st.button("New chat"):
        st.session_state.chat, st.session_state.msgs = CareConnect.new_chat(), []
    if st.button("Reset demo data"):
        hospital_it().reset()
    if llm.available():
        model = config.OLLAMA_MODEL if config.LLM_PROVIDER == "ollama" else config.GEMINI_MODEL
        st.caption(f"AI writer: {config.LLM_PROVIDER} ({model}). If it is off or slow, answers use the IT guide text."
                   + (f" Last problem: {llm.last_error}" if llm.last_error else ""))
    else:
        st.caption("AI writer: off. Answers come straight from the IT guide.")

st.error("**Demo system. Do not type patient information** (names, record numbers, dates of birth of patients).", icon="🔒")
st.title("How can I help with your IT problem today?")


def send(text: str) -> None:
    st.session_state.msgs.append({"role": "user", "text": text})
    r = st.session_state.bot.send(text, user, st.session_state.chat)
    st.session_state.msgs.append({"role": "assistant", "text": r["reply"], "r": r})


c1, c2 = st.columns([3, 2])
with c2:
    if st.button("🚨 Report an outage", type="primary", use_container_width=True,
                 help="Use this when a system is down for more than one person"):
        send("Outage: a core system is down for everyone on my unit")
with c1:
    cols = st.columns(3)
    for i, q in enumerate(QUICK[user]):
        if cols[i].button(q, key=f"q{i}", use_container_width=True):
            send(q)

for n, m in enumerate(st.session_state.msgs):
    with st.chat_message(m["role"], avatar="🚨" if m.get("r", {}).get("outcome") == "urgent" else None):
        st.markdown(m["text"])
        r = m.get("r")
        if not r:
            continue
        if show_trace:
            st.caption(f"{r['category']} (by {r['how']}, {r['confidence']}) · "
                       f"{' → '.join(t['agent'] for t in r['trace'])} · tools: "
                       f"{', '.join(a['tool'] for a in r['actions']) or 'none'} · {r['seconds']} s")
        last = n == len(st.session_state.msgs) - 1
        if last and r["approval"]:
            y, no, _ = st.columns([1, 1, 4])
            if y.button("Yes", type="primary"):
                send("yes"); st.rerun()
            if no.button("No"):
                send("no"); st.rerun()
        elif last and r["outcome"] in {"solved", "no_match"}:
            st.write("Did this help?")
            y, no, _ = st.columns([1, 2, 3])
            if y.button("Yes 👍"):
                FEEDBACK.parent.mkdir(exist_ok=True)
                with open(FEEDBACK, "a", newline="") as f:
                    csv.writer(f).writerow([time.strftime("%Y-%m-%d %H:%M"), user, r["category"], "helpful"])
                st.success("Great, glad it's fixed.")
            if no.button("No, create a ticket"):
                send("Still not working. Create a ticket."); st.rerun()

if prompt := st.chat_input("Describe your IT problem…"):
    send(prompt)
    st.rerun()
