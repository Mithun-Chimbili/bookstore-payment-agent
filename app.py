import uuid
import streamlit as st
from routing_agent import MAX_TXN_LIMIT, build_payment_agent

st.set_page_config(page_title="PageTurn Bookstore — Smart Payment Router", page_icon="📚", layout="wide")

BOOKS = [
    {"id": "B1", "title": "Designing Data-Intensive Applications", "author": "Martin Kleppmann", "price": 1200.0},
    {"id": "B2", "title": "AI Engineering", "author": "Chip Huyen", "price": 1450.0},
    {"id": "B3", "title": "The Psychology of Money", "author": "Morgan Housel", "price": 450.0},
    {"id": "B4", "title": "Clean Architecture", "author": "Robert C. Martin", "price": 850.0},
    {"id": "B5", "title": "System Design Interview", "author": "Alex Xu", "price": 1100.0},
]

# Initialize session state
if "cart" not in st.session_state:
    st.session_state.cart = []
if "balances" not in st.session_state:
    st.session_state.balances = {"CARD": 800.0, "UPI": 2500.0, "WALLET": 1500.0}
if "orders" not in st.session_state:
    st.session_state.orders = []
if "agent" not in st.session_state:
    st.session_state.agent = build_payment_agent()
if "pending_fallback" not in st.session_state:
    st.session_state.pending_fallback = None


def handle_payment_result(result, initial_state, total):
    st.session_state.balances = result["balances"]

    if result["status"] == "SUCCESS":
        st.success(result["user_notification"])
        st.session_state.orders.insert(
            0,
            {
                "txn_id": result["transaction_id"],
                "amount": total,
                "rail": result["current_rail"],
                "items": len(st.session_state.cart),
            },
        )
        st.session_state.cart = []
    elif result["status"] == "REQUIRES_USER_ACTION" and result.get("permission_required_rail"):
        proposed_rail = result["permission_required_rail"]
        pending_state = dict(initial_state)
        pending_state["balances"] = dict(result["balances"])
        pending_state["tried_rails"] = list(result["tried_rails"])
        st.session_state.pending_fallback = {
            "initial_state": pending_state,
            "rail": proposed_rail,
        }
        st.warning(result["user_notification"])
    else:
        st.error(result["user_notification"])

    if result.get("llm_diagnosis"):
        st.warning(f"**LLM Root-Cause Diagnosis:** {result['llm_diagnosis']}")

    with st.expander("🔍 View Autonomous Routing Trace", expanded=True):
        for step in result["audit_log"]:
            st.code(step, language="text")

# ==============================================================================
# Sidebar: Live Balances & Guardrail Simulator
# ==============================================================================
with st.sidebar:
    st.header("💳 Wallet & Rail Balances")
    st.caption("Adjust balances to test routing guardrails. Fallbacks require your approval.")

    st.session_state.balances["CARD"] = st.number_input(
        "Card Available Balance (₹)", min_value=0.0, value=float(st.session_state.balances["CARD"]), step=100.0
    )
    st.session_state.balances["UPI"] = st.number_input(
        "UPI Bank Balance (₹)", min_value=0.0, value=float(st.session_state.balances["UPI"]), step=100.0
    )
    st.session_state.balances["WALLET"] = st.number_input(
        "Store Wallet Balance (₹)", min_value=0.0, value=float(st.session_state.balances["WALLET"]), step=100.0
    )

    st.divider()
    st.header("🛡️ Payment Guardrails")
    st.markdown(f"- **Max Order Limit:** ₹{MAX_TXN_LIMIT:,.2f}")
    st.markdown("- **Fallback Order:** `CARD → UPI → WALLET`")
    st.markdown("- **Customer Approval:** Required before every rail switch")
    simulate_issue = st.selectbox(
        "Simulate Gateway Fault",
        options=["NONE", "GATEWAY_TIMEOUT", "UNMAPPED_CARD_ERROR"],
        help="Test deterministic retry (GATEWAY_TIMEOUT) or LLM diagnosis (UNMAPPED_CARD_ERROR).",
    )

# ==============================================================================
# Main Layout: Bookstore Catalog (Left) & Smart Checkout (Right)
# ==============================================================================
st.title("📚 PageTurn Bookstore")
st.caption("Autonomous Payment Routing & Guardrail Checkout powered by LangGraph")

col_catalog, col_checkout = st.columns([1.3, 1], gap="large")

with col_catalog:
    st.subheader("Book Catalog")
    for book in BOOKS:
        with st.container(border=True):
            c1, c2 = st.columns([3, 1])
            with c1:
                st.markdown(f"**{book['title']}**")
                st.caption(f"by {book['author']}  •  **₹{book['price']:,.2f}**")
            with c2:
                if st.button("Add to Cart", key=f"add_{book['id']}", use_container_width=True):
                    st.session_state.cart.append(book)
                    st.rerun()

with col_checkout:
    st.subheader("🛒 Checkout & Payment")

    if not st.session_state.cart:
        st.info("Your cart is empty. Add books from the catalog to check out.")
    else:
        total = sum(item["price"] for item in st.session_state.cart)
        for idx, item in enumerate(st.session_state.cart):
            r1, r2 = st.columns([4, 1])
            r1.write(f"• {item['title']} — ₹{item['price']:,.2f}")
            if r2.button("✕", key=f"rm_{idx}"):
                st.session_state.cart.pop(idx)
                st.rerun()

        st.markdown(f"### Total: ₹{total:,.2f}")
        st.divider()

        primary_rail = st.radio(
            "Primary Payment Method",
            options=["CARD", "UPI", "WALLET"],
            horizontal=True,
        )

        card_last4 = st.text_input("Card Last 4 Digits", value="4242", max_chars=4)
        cvv = st.text_input("Card CVV (3 digits)", value="123", type="password", max_chars=3)
        upi_id = st.text_input("Fallback UPI ID", value="reader@okaxis")

        if st.session_state.pending_fallback:
            proposed_rail = st.session_state.pending_fallback["rail"]
            st.warning(
                f"Customer permission required: route this payment to **{proposed_rail}**?"
            )
            approve_col, deny_col = st.columns(2)
            if approve_col.button(
                f"Approve routing to {proposed_rail}",
                type="primary",
                use_container_width=True,
            ):
                pending = st.session_state.pending_fallback
                st.session_state.pending_fallback = None
                approved_state = dict(pending["initial_state"])
                approved_state["current_rail"] = pending["rail"]
                approved_state["retry_count"] = 0
                with st.spinner(f"Completing payment via approved {pending['rail']} rail..."):
                    approved_result = st.session_state.agent.invoke(approved_state)
                handle_payment_result(approved_result, approved_state, total)
            if deny_col.button("Cancel / Do not route", use_container_width=True):
                st.session_state.pending_fallback = None
                st.info("Payment was not routed. No additional payment method was used.")
                st.rerun()

        if st.button(f"Pay ₹{total:,.2f}", type="primary", use_container_width=True):
            txn_id = f"ORD-{uuid.uuid4().hex[:6].upper()}"
            initial_state = {
                "transaction_id": txn_id,
                "amount": total,
                "card_last4": card_last4,
                "cvv": cvv,
                "upi_id": upi_id,
                "balances": dict(st.session_state.balances),
                "simulate_issue": simulate_issue,
                "current_rail": primary_rail,
                "tried_rails": [],
                "retry_count": 0,
                "max_retries": 2,
                "status": "PENDING",
                "last_error_code": None,
                "last_raw_response": None,
                "route_decision": None,
                "llm_diagnosis": None,
                "user_notification": None,
                "permission_required_rail": None,
                "audit_log": [],
            }

            with st.spinner("Running guardrails & payment routing agent..."):
                result = st.session_state.agent.invoke(initial_state)
            handle_payment_result(result, initial_state, total)

# ==============================================================================
# Order History
# ==============================================================================
if st.session_state.orders:
    st.divider()
    st.subheader("Recent Completed Orders")
    st.dataframe(st.session_state.orders, use_container_width=True)