import uuid

import streamlit as st

from routing_agent import MAX_TXN_LIMIT, build_payment_agent

st.set_page_config(
    page_title="PageTurn Bookstore",
    page_icon="📚",
    layout="wide",
)

st.markdown(
    """
    <style>
      [data-testid="stAppViewContainer"] {
        background: #f7f4ef;
      }
      [data-testid="stHeader"] {
        background: rgba(247,244,239,0.9);
      }
      [data-testid="stMainBlockContainer"] {
        max-width: 1180px;
        padding-top: 2rem;
      }
      [data-testid="stSidebar"] {
        background: #1f2937;
      }
      [data-testid="stSidebar"] * {
        color: #ffffff;
      }
      #MainMenu, footer { visibility: hidden; }
      .bookstore-brand {
        display: flex;
        align-items: center;
        gap: 10px;
        font-family: Georgia, serif;
        font-size: 24px;
        font-weight: 700;
        color: #1f2937;
      }
      .login-shell {
        min-height: 82vh;
        display: flex;
        align-items: center;
        justify-content: center;
      }
      .login-card {
        background: white;
        border: 1px solid #ece6dc;
        border-radius: 22px;
        box-shadow: 0 18px 55px rgba(74,58,38,0.12);
        padding: 44px;
      }
      .login-hero {
        background: linear-gradient(145deg, #213547 0%, #537083 100%);
        border-radius: 22px;
        color: white;
        min-height: 520px;
        padding: 48px;
        display: flex;
        flex-direction: column;
        justify-content: space-between;
      }
      .login-hero h1 {
        color: white;
        font-family: Georgia, serif;
        font-size: 48px;
        line-height: 1.05;
      }
      .login-hero p {
        color: #dce7ed;
        font-size: 18px;
      }
      .login-card h2 {
        font-family: Georgia, serif;
        color: #1f2937;
      }
      .store-header {
        background: white;
        border: 1px solid #ece6dc;
        border-radius: 18px;
        padding: 18px 24px;
        margin-bottom: 18px;
      }
      [data-testid="stButton"] button {
        border-radius: 10px;
        border: 1px solid #d5d0c7;
      }
    </style>
    """,
    unsafe_allow_html=True,
)

if "authenticated" not in st.session_state:
    st.session_state.authenticated = False
if "authenticated_email" not in st.session_state:
    st.session_state.authenticated_email = ""
if "user_interests" not in st.session_state:
    st.session_state.user_interests = []

if not st.session_state.authenticated:
    st.markdown('<div class="login-shell">', unsafe_allow_html=True)
    hero_col, login_col = st.columns([1.15, 0.85], gap="large")
    with hero_col:
        st.markdown(
            """
            <div class="login-hero">
              <div>
                <div style="font-size:28px;font-weight:700">📚 PageTurn</div>
              </div>
              <div>
                <h1>Stories and ideas worth keeping.</h1>
                <p>Discover hand-picked books and enjoy a thoughtful, protected checkout.</p>
              </div>
              <div style="color:#dce7ed">Curated for curious readers.</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with login_col:
        with st.container(border=True):
            st.markdown("## Welcome back")
            st.caption("Sign in to continue to PageTurn.")
            with st.form("login"):
                email = st.text_input("Email address", placeholder="reader@example.com")
                password = st.text_input("Password", type="password", placeholder="Enter your password")
                interests = st.multiselect(
                    "Reading interests",
                    [
                        "Technology",
                        "Finance",
                        "Business",
                        "Personal Development",
                        "History",
                    ],
                    help="Used to personalize your book recommendations.",
                )
                submitted = st.form_submit_button("Sign in", use_container_width=True, type="primary")
            if submitted:
                if "@" not in email or len(password) < 6:
                    st.error("Enter a valid email and a password of at least 6 characters.")
                elif not interests:
                    st.error("Select at least one reading interest.")
                else:
                    st.session_state.authenticated = True
                    st.session_state.authenticated_email = email.strip()
                    st.session_state.user_interests = interests
                    st.rerun()
            st.markdown("<hr>", unsafe_allow_html=True)
            if st.button("Explore with demo account", use_container_width=True):
                st.session_state.authenticated = True
                st.session_state.authenticated_email = "demo@pageturn.com"
                st.session_state.user_interests = ["Technology", "Business"]
                st.rerun()
            st.caption("Demo sign-in only — connect a secure identity provider for production.")
    st.markdown("</div>", unsafe_allow_html=True)
    st.stop()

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


top_left, top_right = st.columns([4, 1])
with top_left:
    st.markdown('<div class="store-header">', unsafe_allow_html=True)
    st.markdown('<div class="bookstore-brand">📚 PageTurn Bookstore</div>', unsafe_allow_html=True)
    st.caption("Curated books, live inventory, and a protected checkout.")
    st.markdown("</div>", unsafe_allow_html=True)
with top_right:
    st.caption(st.session_state.authenticated_email)
    if st.button("Sign out", use_container_width=True):
        st.session_state.authenticated = False
        st.session_state.authenticated_email = ""
        st.session_state.user_interests = []
        st.session_state.cart = []
        st.rerun()

with st.expander("Your reading interests", expanded=False):
    interest_options = [
        "Technology",
        "Finance",
        "Business",
        "Personal Development",
        "History",
    ]
    updated_interests = st.multiselect(
        "Choose interests",
        interest_options,
        default=st.session_state.user_interests,
        key="interest_editor",
    )
    if st.button("Save interests", use_container_width=False):
        if updated_interests:
            st.session_state.user_interests = updated_interests
            st.success("Reading interests saved.")
            st.rerun()
        else:
            st.error("Select at least one reading interest.")

recommended = [
    book for book in BOOKS
    if book["category"] in st.session_state.user_interests
]
if recommended:
    st.subheader("For you")
    rec_cols = st.columns(min(3, len(recommended)))
    for col, book in zip(rec_cols, recommended[:3]):
        with col:
            with st.container(border=True):
                st.markdown(f"**{book['title']}**")
                st.caption(f"{book['author']} · {book['category']}")
                st.markdown(f"₹{book['price']:,.2f}")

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
