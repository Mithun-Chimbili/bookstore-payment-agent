import uuid

import streamlit as st

from routing_agent import MAX_TXN_LIMIT, build_payment_agent

st.set_page_config(
    page_title="PageTurn Bookstore",
    page_icon="📚",
    layout="wide",
)

BOOKS = [
    {"id": "B1", "title": "Designing Data-Intensive Applications", "author": "Martin Kleppmann", "price": 1200.0, "category": "Technology", "stock": 8},
    {"id": "B2", "title": "AI Engineering", "author": "Chip Huyen", "price": 1450.0, "category": "Technology", "stock": 5},
    {"id": "B3", "title": "The Psychology of Money", "author": "Morgan Housel", "price": 450.0, "category": "Finance", "stock": 12},
    {"id": "B4", "title": "Clean Architecture", "author": "Robert C. Martin", "price": 850.0, "category": "Technology", "stock": 7},
    {"id": "B5", "title": "System Design Interview", "author": "Alex Xu", "price": 1100.0, "category": "Technology", "stock": 6},
    {"id": "B6", "title": "Atomic Habits", "author": "James Clear", "price": 650.0, "category": "Personal Development", "stock": 15},
    {"id": "B7", "title": "Deep Work", "author": "Cal Newport", "price": 550.0, "category": "Personal Development", "stock": 9},
    {"id": "B8", "title": "The Pragmatic Programmer", "author": "David Thomas & Andrew Hunt", "price": 950.0, "category": "Technology", "stock": 4},
    {"id": "B9", "title": "Zero to One", "author": "Peter Thiel", "price": 600.0, "category": "Business", "stock": 10},
    {"id": "B10", "title": "Sapiens", "author": "Yuval Noah Harari", "price": 750.0, "category": "History", "stock": 11},
    {"id": "B11", "title": "The Lean Startup", "author": "Eric Ries", "price": 700.0, "category": "Business", "stock": 6},
    {"id": "B12", "title": "Introduction to Algorithms", "author": "Thomas H. Cormen", "price": 1600.0, "category": "Technology", "stock": 3},
]

BOOK_BY_ID = {book["id"]: book for book in BOOKS}

if "cart" not in st.session_state:
    st.session_state.cart = []
if "stock" not in st.session_state:
    st.session_state.stock = {book["id"]: book["stock"] for book in BOOKS}
if "orders" not in st.session_state:
    st.session_state.orders = []
if "agent" not in st.session_state:
    st.session_state.agent = build_payment_agent()
if "pending_fallback" not in st.session_state:
    st.session_state.pending_fallback = None
if "routing_balances" not in st.session_state:
    # Internal demo routing capacity. This is intentionally never shown to customers.
    st.session_state.routing_balances = {"CARD": 800.0, "UPI": 2500.0, "WALLET": 1500.0}


def decrement_stock(cart):
    for item in cart:
        book_id = item["id"]
        st.session_state.stock[book_id] = max(0, st.session_state.stock[book_id] - 1)


def handle_payment_result(result, initial_state, total):
    st.session_state.routing_balances = result["balances"]

    if result["status"] == "SUCCESS":
        purchased_cart = list(st.session_state.cart)
        st.success(result["user_notification"])
        st.session_state.orders.insert(
            0,
            {
                "Order": result["transaction_id"],
                "Amount (₹)": total,
                "Method": result["current_rail"],
                "Items": len(purchased_cart),
                "Status": "Confirmed",
            },
        )
        decrement_stock(purchased_cart)
        st.session_state.cart = []
        st.session_state.pending_fallback = None
        st.balloons()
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


st.title("📚 PageTurn Bookstore")
st.caption("Curated books, live inventory, and a protected checkout.")
st.info("Demo checkout — no real payment is processed and no funds are moved.", icon="ℹ️")

search = st.text_input("Search books or authors", placeholder="Search title or author")
categories = ["All"] + sorted({book["category"] for book in BOOKS})
category = st.selectbox("Category", categories)

catalog_books = [
    book for book in BOOKS
    if (category == "All" or book["category"] == category)
    and (
        not search
        or search.lower() in book["title"].lower()
        or search.lower() in book["author"].lower()
    )
]

left, right = st.columns([1.45, 1], gap="large")

with left:
    st.subheader("Book Catalog")
    if not catalog_books:
        st.info("No books match your search.")

    for book in catalog_books:
        available = st.session_state.stock[book["id"]]
        with st.container(border=True):
            c1, c2 = st.columns([3.2, 1])
            with c1:
                st.markdown(f"**{book['title']}**")
                st.caption(f"{book['author']} · {book['category']}")
                st.markdown(f"₹{book['price']:,.2f}")
            with c2:
                if available > 0:
                    st.caption(f"In stock: {available}")
                    if st.button("Add to cart", key=f"add_{book['id']}", use_container_width=True):
                        in_cart = sum(1 for item in st.session_state.cart if item["id"] == book["id"])
                        if in_cart < available:
                            st.session_state.cart.append(dict(book))
                            st.rerun()
                        else:
                            st.error("No more copies available.")
                else:
                    st.caption("Out of stock")
                    st.button("Unavailable", key=f"unavailable_{book['id']}", disabled=True, use_container_width=True)

with right:
    st.subheader("🛒 Your cart")
    if not st.session_state.cart:
        st.info("Your cart is empty.")
    else:
        cart_quantities = {}
        for item in st.session_state.cart:
            cart_quantities[item["id"]] = cart_quantities.get(item["id"], 0) + 1

        for book_id, quantity in cart_quantities.items():
            book = BOOK_BY_ID[book_id]
            r1, r2 = st.columns([4, 1])
            r1.write(f"{book['title']} × {quantity}")
            r1.caption(f"₹{book['price']:,.2f} each")
            if r2.button("Remove", key=f"remove_{book_id}", use_container_width=True):
                st.session_state.cart = [item for item in st.session_state.cart if item["id"] != book_id]
                st.rerun()

        total = sum(item["price"] for item in st.session_state.cart)
        st.markdown(f"### Total: ₹{total:,.2f}")
        st.divider()

        with st.form("checkout_details"):
            st.subheader("Customer & delivery")
            name = st.text_input("Full name")
            email = st.text_input("Email")
            address = st.text_area("Delivery address")
            rail = st.radio(
                "Demo payment method",
                ["Credit/Debit Card", "UPI", "Wallet"],
                horizontal=False,
            )
            rail_value = {"Credit/Debit Card": "CARD", "UPI": "UPI", "Wallet": "WALLET"}[rail]
            card_last4 = ""
            cvv = ""
            upi_id = ""
            if rail_value == "CARD":
                card_last4 = st.text_input("Card last 4 digits", value="4242", max_chars=4)
                cvv = st.text_input("Card CVV", value="123", type="password", max_chars=3)
            if rail_value == "UPI":
                upi_id = st.text_input("UPI ID", value="reader@okaxis")
            submit = st.form_submit_button("Continue to protected checkout", use_container_width=True)

        if submit:
            if not name.strip() or not email.strip() or "@" not in email or not address.strip():
                st.error("Enter a valid name, email, and delivery address.")
            elif total > MAX_TXN_LIMIT:
                st.error(f"This demo checkout limit is ₹{MAX_TXN_LIMIT:,.2f}.")
            elif rail_value == "CARD" and (len(cvv) != 3 or not cvv.isdigit()):
                st.error("Enter a valid 3-digit card CVV.")
            elif rail_value == "UPI" and "@" not in upi_id:
                st.error("Enter a valid UPI ID.")
            else:
                txn_id = f"ORD-{uuid.uuid4().hex[:8].upper()}"
                initial_state = {
                    "transaction_id": txn_id,
                    "amount": total,
                    "card_last4": card_last4 or "4242",
                    "cvv": cvv or "123",
                    "upi_id": upi_id or "reader@okaxis",
                    "balances": dict(st.session_state.routing_balances),
                    "simulate_issue": "NONE",
                    "current_rail": rail_value,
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
                with st.spinner("Checking guardrails and demo routing…"):
                    result = st.session_state.agent.invoke(initial_state)
                handle_payment_result(result, initial_state, total)

        if st.session_state.pending_fallback:
            proposed_rail = st.session_state.pending_fallback["rail"]
            st.warning(f"Another payment method — {proposed_rail} — is available. Do you approve routing?")
            approve_col, cancel_col = st.columns(2)
            if approve_col.button(f"Approve {proposed_rail}", type="primary", use_container_width=True):
                pending = st.session_state.pending_fallback
                approved_state = dict(pending["initial_state"])
                approved_state["current_rail"] = pending["rail"]
                approved_state["retry_count"] = 0
                with st.spinner(f"Completing protected demo checkout via {pending['rail']}…"):
                    approved_result = st.session_state.agent.invoke(approved_state)
                handle_payment_result(approved_result, approved_state, total)
            if cancel_col.button("Cancel routing", use_container_width=True):
                st.session_state.pending_fallback = None
                st.info("Payment routing stopped. No fallback was used.")
                st.rerun()

if st.session_state.orders:
    st.divider()
    st.subheader("Order history")
    st.dataframe(st.session_state.orders, use_container_width=True, hide_index=True)

st.caption("© PageTurn Bookstore · Demo interface; connect a licensed payment provider and secure inventory backend for production.")
