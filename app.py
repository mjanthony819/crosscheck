"""Crosscheck: a village of LLM suspects, and a case you can actually be marked on."""

from __future__ import annotations

import html
import os

import streamlit as st

from engine.case import load_case
from engine.game import Game
from engine.llm import LLMClient, LLMError

MAX_TURNS = 20
MAX_CITES = 4
DEFAULT_MODEL = "openai/gpt-oss-120b"

st.set_page_config(page_title="Crosscheck", page_icon="🕯", layout="wide")

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=EB+Garamond:ital,wght@0,400;0,600;1,400&family=IBM+Plex+Mono:wght@400;500&display=swap');

.stApp { background: #14110e; color: #e8e0d2; }
section[data-testid="stSidebar"] { background: #1b1713; border-right: 1px solid #2e2721; }
h1, h2, h3, h4 { font-family: 'EB Garamond', Georgia, serif !important; letter-spacing: .01em; }
html, body, [class*="css"] { font-family: 'EB Garamond', Georgia, serif; }
code, .mono { font-family: 'IBM Plex Mono', monospace !important; }

.cc-title { font-family:'EB Garamond',serif; font-size:2.5rem; letter-spacing:.18em; text-transform:uppercase; margin:0; color:#f3ead9; }
.cc-sub { color:#a89b86; font-size:.95rem; margin-top:.2rem; }
.cc-rule { height:1px; background:linear-gradient(90deg,#8a6f45,transparent); margin:.6rem 0 1rem; }

.cc-card { background:#1b1713; border:1px solid #2e2721; border-radius:10px; padding:.9rem 1rem; margin-bottom:.7rem; }
.cc-suspect { display:flex; gap:.7rem; align-items:center; }
.cc-mono { width:38px; height:38px; border-radius:50%; display:flex; align-items:center; justify-content:center;
           font-family:'IBM Plex Mono',monospace; font-size:.8rem; color:#14110e; font-weight:600; flex:0 0 38px; }
.cc-name { font-weight:600; font-size:1.02rem; }
.cc-role { color:#9b8f7c; font-size:.8rem; }
.cc-tag { font-family:'IBM Plex Mono',monospace; font-size:.62rem; text-transform:uppercase; letter-spacing:.08em;
          padding:.1rem .4rem; border-radius:3px; border:1px solid #4a3f33; color:#c9bda6; }
.cc-tag.warn { border-color:#8a4b3a; color:#e2a08c; }
.cc-tag.ok { border-color:#4f6f52; color:#a8cfa9; }

.cc-turn { margin:.55rem 0; display:flex; gap:.6rem; }
.cc-turn .who { font-family:'IBM Plex Mono',monospace; font-size:.62rem; color:#8d8170; text-transform:uppercase; letter-spacing:.1em; }
.cc-bubble { background:#1f1a15; border:1px solid #302820; border-left:3px solid #8a6f45; border-radius:8px; padding:.6rem .8rem; line-height:1.5; }
.cc-bubble.me { border-left-color:#3f6b7a; background:#18201f; }
.cc-quote { font-size:.92rem; }
.cc-ev { font-family:'IBM Plex Mono',monospace; font-size:.68rem; color:#8d8170; margin-top:.35rem; }
.cc-whisper { border-left:2px solid #5c4a6b; padding:.4rem .7rem; margin:.45rem 0; background:#191520; border-radius:0 6px 6px 0; font-size:.92rem; }
.cc-whisper .who { color:#a58fbf; font-family:'IBM Plex Mono',monospace; font-size:.62rem; text-transform:uppercase; letter-spacing:.08em; }
.cc-score { font-family:'IBM Plex Mono',monospace; font-size:3rem; color:#e8d9b8; }
.cc-band { font-family:'EB Garamond',serif; font-size:1.5rem; }
.cc-note { color:#b3a692; font-size:.9rem; }
div[data-testid="stMetricValue"] { font-family:'IBM Plex Mono',monospace; }
.stButton button { background:#241e18; border:1px solid #3a3128; color:#e8e0d2; }
.stButton button:hover { border-color:#8a6f45; color:#fff; }
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)


# --------------------------------------------------------------------- helpers
def esc(text: str) -> str:
    return html.escape(str(text)).replace("\n", "<br>")


@st.cache_resource(show_spinner=False)
def get_case():
    return load_case()


def api_key() -> str | None:
    key = None
    try:
        key = st.secrets.get("GROQ_API_KEY")
    except Exception:
        key = None
    key = key or os.environ.get("GROQ_API_KEY")
    if not key:
        key = st.session_state.get("byok") or None
    return key


@st.cache_resource(show_spinner=False)
def llm_for(key: str, model: str):
    return LLMClient(key, model=model, max_tokens=600, reasoning_effort="low", retries=2)


def new_game() -> None:
    case = get_case()
    key = api_key()
    st.session_state.pop("verdict", None)
    st.session_state.pop("accuse_error", None)
    st.session_state.chat = {s.id: [] for s in case.suspects}
    st.session_state.selected = case.suspects[0].id
    st.session_state.pending = None
    if key:
        st.session_state.game = Game(case, llm_for(key, DEFAULT_MODEL), seed=7)
    else:
        st.session_state.game = None


def ensure_state() -> None:
    if "chat" not in st.session_state:
        new_game()


def ask(suspect_id: str, question: str) -> None:
    game: Game = st.session_state.game
    if game is None:
        return
    chat = st.session_state.chat[suspect_id]
    chat.append({"role": "me", "text": question})
    with st.spinner("The room is quiet for a moment..."):
        try:
            out = game.ask(suspect_id, question)
        except (LLMError, ValueError) as exc:
            chat.pop()
            st.session_state.flash = f"The village line is busy ({exc}). Ask again in a moment."
            return
    if out.get("error"):
        chat.pop()
        st.session_state.flash = out["error"]
        return
    chat.append(
        {
            "role": "them",
            "text": out["reply"],
            "claims": out.get("claims", []),
            "trust": out.get("trust"),
        }
    )
    if out.get("whisper"):
        st.session_state.whisper_new = True


def trust_pips(trust: int) -> str:
    level = max(0, min(3, trust + 1)) if trust >= 0 else 0
    return "●" * level + "○" * (3 - level)


# ----------------------------------------------------------------------- state
case = get_case()
ensure_state()
game: Game | None = st.session_state.game

st.markdown(
    f"""<div class="cc-title">Crosscheck</div>
    <div class="cc-sub">{esc(case.title)} · {esc(case.setting)} · a case that is fixed, and marked</div>
    <div class="cc-rule"></div>""",
    unsafe_allow_html=True,
)

if game is None:
    st.warning(
        "This build has no key of its own, so the suspects cannot speak until one is supplied. "
        "Paste a free Groq key from console.groq.com/keys and the case opens."
    )
    with st.form("boot_key"):
        boot = st.text_input("Groq API key", type="password", placeholder="gsk_...")
        if st.form_submit_button("Open the case") and boot.strip():
            st.session_state["byok"] = boot.strip()
            new_game()
            st.rerun()
    st.caption("The key stays in this browser session and is sent only to Groq.")
    st.stop()

flash = st.session_state.pop("flash", None)
if flash:
    st.info(flash)


# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.markdown("### The case")
    st.markdown(
        f"**{esc(case.victim['name'])}**, {case.victim['age']}, {esc(case.victim['role'])}. "
        f"{esc(case.victim['found'])}."
    )
    st.markdown(
        f"**Death window:** {case.window['start']} to {case.window['end']}. {esc(case.window['note'])}"
    )
    for item in case.evidence:
        with st.expander(item["title"]):
            st.write(item["text"])

    st.markdown("### The room")
    left = MAX_TURNS - game.turn
    st.metric("Questions left", f"{max(0, left)}")
    st.caption(
        f"{len(game.ledger.claims)} statements in the ledger · "
        f"{len(game.ledger.contradictions())} contradictions caught · "
        f"{len(game.whispers)} whispers overheard"
    )
    if st.button("Constable's nudge", use_container_width=True):
        hint = game.hint()
        st.session_state.nudge = hint or "The constable has nothing more for you yet. Keep asking."
    if st.session_state.get("nudge"):
        st.info(st.session_state["nudge"])

    st.markdown("---")
    with st.expander("Use your own key"):
        st.text_input(
            "Groq API key",
            key="byok",
            type="password",
            help="Free at console.groq.com/keys. The hosted key is rate limited; your own is not.",
        )
        st.caption("Changing the key starts a fresh case.")
        if st.button("Apply key"):
            new_game()
            st.rerun()
    if st.button("Start the case again", use_container_width=True):
        new_game()
        st.rerun()
    st.caption(
        "Suspects are language models. The case, the facts, the contradictions and the mark are not: "
        "they are fixed data and plain Python."
    )


# ------------------------------------------------------------------ verdict
verdict = st.session_state.get("verdict")
if verdict:
    st.markdown(f"### The county's finding")
    c1, c2 = st.columns([1, 2])
    with c1:
        st.markdown(
            f'<div class="cc-score">{verdict["score"]} / {verdict["max_score"]}</div>'
            f'<div class="cc-band">{esc(verdict["band"])}</div>'
            f'<div class="cc-note">{esc(verdict["band_note"])}</div>',
            unsafe_allow_html=True,
        )
    with c2:
        st.markdown(f"**You accused {esc(verdict['culprit_name'])}.**")
        for link in verdict["links"]:
            mark = "✅" if link["satisfied"] else "⬜"
            st.markdown(f"{mark} **{link['id']} — {esc(link['label'])}**  \n<span class='cc-note'>{esc(link['detail'])}</span>", unsafe_allow_html=True)
        for note in verdict["notes"]:
            st.caption(note)
    with st.expander("What actually happened", expanded=True):
        st.write(verdict["ground_truth"])
        st.caption(
            "Every statement above was made by a language model in character. The mark came from the fixed case data: "
            "which facts your cited claims established, checked in Python."
        )
    if st.button("Take the case again", type="primary"):
        new_game()
        st.rerun()
    st.stop()


# ------------------------------------------------------------------- columns
col_cast, col_room, col_book = st.columns([1.05, 1.75, 1.25], gap="medium")

with col_cast:
    st.markdown("#### In the village")
    for s in case.suspects:
        mem = game.memory(s.id)
        changed = game.ledger.story_changed(s.id)
        selected = st.session_state.selected == s.id
        tags = []
        if changed:
            tags.append('<span class="cc-tag warn">story changed</span>')
        if mem.cracked:
            tags.append('<span class="cc-tag warn">broken</span>')
        if mem.trust >= 2:
            tags.append('<span class="cc-tag ok">warm to you</span>')
        st.markdown(
            f"""<div class="cc-card" style="{'border-color:' + s.accent if selected else ''}">
              <div class="cc-suspect">
                <div class="cc-mono" style="background:{s.accent}">{esc(s.monogram)}</div>
                <div>
                  <div class="cc-name">{esc(s.name)}</div>
                  <div class="cc-role">{esc(s.role)}</div>
                </div>
              </div>
              <div class="cc-role" style="margin-top:.45rem">{esc(s.one_line)}</div>
              <div class="cc-ev">trust {trust_pips(mem.trust)} · {len(game.ledger.claims_by(s.id))} statements {' '.join(tags)}</div>
            </div>""",
            unsafe_allow_html=True,
        )
        if st.button("Question", key=f"pick_{s.id}", use_container_width=True):
            st.session_state.selected = s.id
            if not st.session_state.chat[s.id] and s.opening:
                opening = game.opening(s.id)
                if opening:
                    st.session_state.chat[s.id].append({"role": "them", "text": opening, "claims": [], "trust": 0})
            st.rerun()

with col_room:
    sid = st.session_state.selected
    suspect = case.suspect(sid)
    st.markdown(
        f"<div class='cc-suspect'><div class='cc-mono' style='background:{suspect.accent}'>{esc(suspect.monogram)}</div>"
        f"<div><div class='cc-name'>{esc(suspect.name)}</div><div class='cc-role'>{esc(suspect.role)}</div></div></div>",
        unsafe_allow_html=True,
    )
    st.markdown("<div class='cc-rule'></div>", unsafe_allow_html=True)

    for msg in st.session_state.chat[sid]:
        if msg["role"] == "me":
            st.markdown(
                f"""<div class="cc-turn" style="justify-content:flex-end">
                  <div class="cc-bubble me"><div class="who">you</div><div class="cc-quote">{esc(msg['text'])}</div></div>
                </div>""",
                unsafe_allow_html=True,
            )
        else:
            ev = ""
            for c in msg.get("claims") or []:
                if c["kind"] == "fact":
                    ev += f"ledger {c['id']} · fact {c['fact']} "
                else:
                    ev += f"ledger {c['id']} · {c['topic']}={c['value']} "
                if c.get("contradiction"):
                    ev += "· CONTRADICTS AN EARLIER ANSWER "
            st.markdown(
                f"""<div class="cc-turn">
                  <div class="cc-bubble"><div class="who">{esc(suspect.name)}</div>
                  <div class="cc-quote">{esc(msg['text'])}</div>
                  {f'<div class="cc-ev">{esc(ev)}</div>' if ev else ''}</div>
                </div>""",
                unsafe_allow_html=True,
            )

    if not st.session_state.chat[sid]:
        st.caption("They have not said a word to you yet.")

    suggestions = [
        "Where were you at half past nine?",
        "Who had reason to hurt Elias Rook?",
        "What did you see or hear that night?",
    ]
    cols = st.columns(len(suggestions))
    for col, text in zip(cols, suggestions):
        if col.button(text, key=f"sug_{sid}_{text[:12]}", use_container_width=True):
            st.session_state.pending = text
            st.rerun()

    if game.turn >= MAX_TURNS:
        st.info("You have asked the questions the county will pay for. Make your accusation in the Accuse tab.")
        st.stop()

    with st.form(key=f"ask_{sid}", clear_on_submit=True):
        q = st.text_input(
            "Put it to them",
            value=st.session_state.get("pending") or "",
            placeholder="Ask what you like. They will lie if it suits them.",
            label_visibility="collapsed",
        )
        sent = st.form_submit_button("Ask", use_container_width=True)
    if sent and q.strip():
        st.session_state.pending = None
        ask(sid, q.strip())
        st.rerun()

with col_book:
    tab_ledger, tab_whispers, tab_accuse = st.tabs(["Ledger", "Whispers", "Accuse"])

    with tab_ledger:
        st.caption("Every claim that mattered, in order. Contradictions are found in code, not by a model's opinion.")
        rows = game.ledger.as_rows()
        if not rows:
            st.write("Nothing yet.")
        for row in rows:
            flag = " ⚠︎" if row["contradicts"] else ""
            label = row["fact"] if row["kind"] == "fact" else f"{row['topic']}={row['value']}"
            st.markdown(
                f"<div class='cc-ev'>{row['id']} · turn {row['turn']} · {esc(case.suspect(row['speaker']).name)} · "
                f"<b>{esc(label)}{flag}</b><br>“{esc(row['quote'][:160])}”</div>",
                unsafe_allow_html=True,
            )

    with tab_whispers:
        st.caption("They talk to each other between your questions. What one hears, the other remembers.")
        if not game.whispers:
            st.write("Nothing overheard yet. Ask a question or two.")
        for w in game.whispers[-8:]:
            st.markdown(
                f"<div class='cc-whisper'><div class='who'>{esc(w.speaker_name)} → {esc(w.target_name)}</div>"
                f"{esc(w.line)}</div>",
                unsafe_allow_html=True,
            )

    with tab_accuse:
        st.caption(
            f"Name the killer and up to {MAX_CITES} things that prove it. You get one accusation."
        )
        evidence = game.evidence_claims()
        if not evidence:
            st.write("You have nothing to cite yet. Press them until they give you something that can be checked.")
        else:
            options = {c.id: f"{c.id} · {case.suspect(c.speaker).name}: “{c.quote[:70]}”" for c in evidence}
            pick = st.selectbox("Who did it?", [s.id for s in case.suspects],
                                format_func=lambda i: case.suspect(i).name, key="accuse_who")
            cited = st.multiselect("What proves it?", list(options.keys()),
                                   format_func=lambda i: options[i], key="accuse_cites",
                                   max_selections=MAX_CITES)
            if st.button("Accuse", type="primary", use_container_width=True):
                st.session_state.verdict = game.accuse(pick, cited).as_dict()
                st.rerun()
