"""Streamlit UI for DealDesk.

Run:
    streamlit run app/main.py
"""

import os
import sys

import streamlit as st
from dotenv import load_dotenv

load_dotenv()
sys.path.insert(0, ".")

from pipeline.demo import is_demo_mode  # noqa: E402
from pipeline.evaluator import evaluate_offer  # noqa: E402
from pipeline.schema import Offer  # noqa: E402

DECISION_META = {
    "approve": {"label": "ZATWIERDŹ", "color": "#1b7f37", "emoji": "✅"},
    "escalate": {"label": "ESKALUJ", "color": "#b58900", "emoji": "⚠️"},
    "counter_propose": {"label": "KONTRPROPOZYCJA", "color": "#c0392b", "emoji": "🔄"},
}

st.set_page_config(page_title="DealDesk", page_icon="🤝", layout="centered")

st.title("🤝 DealDesk")
st.caption("Ocena ofert handlowych B2B względem polityki cenowej i historii kontraktów (RAG + Claude).")

if is_demo_mode():
    st.info(
        "**Tryb demo** — ocena regułowa bez wywołań API (retrieval po parametrach, "
        "decyzja z reguł polityki). Ustaw klucze w `.env` i uruchom bez `DEALDESK_DEMO`, "
        "aby użyć pełnego pipeline'u RAG + Claude."
    )

with st.form("offer_form"):
    st.subheader("Nowa oferta")
    col1, col2 = st.columns(2)
    with col1:
        client_name = st.text_input("Nazwa klienta", value="Acme Corp")
        product = st.text_input("Produkt / usługa", value="licencja SaaS (subskrypcja roczna)")
        volume = st.number_input("Wolumen (jednostki/licencje)", min_value=0, value=300, step=10)
    with col2:
        discount_pct = st.slider("Rabat (%)", min_value=0.0, max_value=40.0, value=15.0, step=0.5)
        payment_terms_days = st.number_input("Termin płatności (dni)", min_value=0, value=45, step=5)
        contract_value = st.number_input("Wartość kontraktu (PLN)", min_value=0.0, value=180000.0, step=1000.0)

    submitted = st.form_submit_button("Oceń ofertę", type="primary", use_container_width=True)

# ?autorun=1 evaluates the pre-filled example on page load (useful for demo links).
autorun = st.query_params.get("autorun") == "1"

if submitted or autorun:
    if not is_demo_mode() and (
        not os.environ.get("ANTHROPIC_API_KEY") or not os.environ.get("OPENAI_API_KEY")
    ):
        st.error(
            "Brak kluczy API. Ustaw ANTHROPIC_API_KEY i OPENAI_API_KEY w pliku .env, "
            "albo uruchom w trybie demo: DEALDESK_DEMO=1 streamlit run app/main.py"
        )
        st.stop()

    offer = Offer(
        client_name=client_name,
        product=product,
        discount_pct=discount_pct,
        payment_terms_days=payment_terms_days,
        volume=volume,
        contract_value=contract_value,
    )

    try:
        with st.spinner("Analiza precedensów i ocena oferty..."):
            result = evaluate_offer(offer)
    except FileNotFoundError:
        st.error("Brak indeksu wektorowego. Uruchom najpierw: python scripts/build_index.py")
        st.stop()
    except Exception as e:  # noqa: BLE001
        st.error(f"Błąd podczas oceny: {e}")
        st.stop()

    meta = DECISION_META.get(result.decision, DECISION_META["escalate"])
    st.markdown(
        f"""
        <div style="background:{meta['color']};color:white;padding:16px 20px;border-radius:12px;
        font-size:24px;font-weight:700;text-align:center;margin:8px 0 4px;">
        {meta['emoji']} {meta['label']}
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.caption(f"Pewność: {result.confidence:.0%}")

    st.subheader("Uzasadnienie")
    st.write(result.reasoning)

    if result.policy_flags:
        st.subheader("Flagi polityki")
        for flag in result.policy_flags:
            st.markdown(f"- {flag}")

    if result.decision == "counter_propose" and result.counter_proposal:
        cp = result.counter_proposal
        st.subheader("Sugerowana kontrpropozycja")
        c1, c2 = st.columns(2)
        c1.metric("Rabat", f"{cp.discount_pct}%")
        c2.metric("Termin płatności", f"{cp.payment_terms_days} dni")
        st.write(cp.rationale)

    if result.similar_contracts:
        st.subheader("Podobne kontrakty (precedensy)")
        for sc in result.similar_contracts:
            with st.expander(f"{sc.contract_id} — podobieństwo {sc.similarity_score:.2f}"):
                st.write(f"**Dlaczego istotny:** {sc.why_relevant}")
                path = f"data/raw_contracts/{sc.contract_id}.txt"
                if os.path.exists(path):
                    with open(path, encoding="utf-8") as f:
                        st.text(f.read())
