import operator
import os
import time
from typing import Annotated, Literal, Optional, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

RailType = Literal["CARD", "UPI", "WALLET"]
RAIL_PRIORITY: list[RailType] = ["CARD", "UPI", "WALLET"]
MAX_TXN_LIMIT = 10000.0  # Payment guardrail: max single order limit (INR)


class PaymentState(TypedDict):
    transaction_id: str
    amount: float
    card_last4: str
    cvv: str
    upi_id: str
    balances: dict[str, float]
    simulate_issue: str  # "NONE" | "GATEWAY_TIMEOUT" | "UNMAPPED_CARD_ERROR"
    current_rail: RailType
    tried_rails: list[str]
    retry_count: int
    max_retries: int
    status: Literal["PENDING", "SUCCESS", "FAILED", "REQUIRES_USER_ACTION"]
    last_error_code: Optional[str]
    last_raw_response: Optional[str]
    route_decision: Optional[str]
    llm_diagnosis: Optional[str]
    user_notification: Optional[str]
    permission_required_rail: Optional[RailType]
    audit_log: Annotated[list[str], operator.add]


class DiagnosticResult(BaseModel):
    root_cause_summary: str = Field(description="Concise technical root cause.")
    should_try_next_rail: bool = Field(
        description="True if another untried rail could succeed."
    )
    user_notification: str = Field(
        description="Clear, jargon-free message for the customer."
    )


def _next_untried_rail(tried: list[str]) -> Optional[RailType]:
    for rail in RAIL_PRIORITY:
        if rail not in tried:
            return rail
    return None


# ==============================================================================
# Node 1: Pre-Payment Guardrails
# ==============================================================================
def guardrail_check_node(state: PaymentState) -> dict:
    amount = state["amount"]

    if amount <= 0:
        return {
            "status": "FAILED",
            "route_decision": "END_FAIL",
            "user_notification": "Cart is empty. Add at least one book to check out.",
            "audit_log": ["[GUARDRAIL] Blocked: Order amount must be > ₹0."],
        }

    if amount > MAX_TXN_LIMIT:
        return {
            "status": "REQUIRES_USER_ACTION",
            "route_decision": "END_FAIL",
            "user_notification": (
                f"Order total ₹{amount:,.2f} exceeds the single-transaction guardrail "
                f"limit of ₹{MAX_TXN_LIMIT:,.2f}. Please split your order."
            ),
            "audit_log": [
                f"[GUARDRAIL] Blocked: ₹{amount:,.2f} exceeds ₹{MAX_TXN_LIMIT:,.2f} limit."
            ],
        }

    if state["current_rail"] == "CARD" and (len(state["cvv"]) != 3 or not state["cvv"].isdigit()):
        return {
            "status": "REQUIRES_USER_ACTION",
            "route_decision": "END_FAIL",
            "user_notification": "Invalid Card CVV. Please enter a 3-digit CVV to proceed.",
            "audit_log": ["[GUARDRAIL] Blocked: Invalid 3-digit CVV format."],
        }

    if "@" not in state["upi_id"]:
        return {
            "status": "REQUIRES_USER_ACTION",
            "route_decision": "END_FAIL",
            "user_notification": "Invalid fallback UPI ID format (expected name@bank).",
            "audit_log": ["[GUARDRAIL] Blocked: Invalid UPI VPA format."],
        }

    return {
        "route_decision": "PROCEED",
        "audit_log": [
            f"[GUARDRAIL] Passed (Amount ₹{amount:,.2f} <= ₹{MAX_TXN_LIMIT:,.2f}, credentials valid)."
        ],
    }


# ==============================================================================
# Node 2: Execute Payment + Balance Guardrail
# ==============================================================================
def execute_payment_node(state: PaymentState) -> dict:
    rail = state["current_rail"]
    attempt = state["retry_count"]
    amount = state["amount"]
    balances = dict(state["balances"])
    available = balances.get(rail, 0.0)

    tried = list(state["tried_rails"])
    if rail not in tried:
        tried.append(rail)

    # Simulated gateway fault injection (first attempt on CARD)
    if state["simulate_issue"] == "GATEWAY_TIMEOUT" and rail == "CARD" and attempt == 0:
        return {
            "last_error_code": "GATEWAY_TIMEOUT",
            "last_raw_response": "504 Upstream Acquirer Timeout after 3000ms",
            "tried_rails": tried,
            "audit_log": [
                f"[EXECUTE] Rail={rail} Attempt={attempt + 1} -> GATEWAY_TIMEOUT"
            ],
        }

    if state["simulate_issue"] == "UNMAPPED_CARD_ERROR" and rail == "CARD":
        return {
            "last_error_code": "ERR_ISO8583_91_HSM_DESYNC",
            "last_raw_response": "Raw 0110 Response: Field 39=91, Acquirer HSM MAC key mismatch",
            "tried_rails": tried,
            "audit_log": [
                f"[EXECUTE] Rail={rail} Attempt={attempt + 1} -> ERR_ISO8583_91_HSM_DESYNC"
            ],
        }

    # Balance guardrail check
    if available < amount:
        return {
            "last_error_code": "INSUFFICIENT_FUNDS",
            "last_raw_response": f"Available {rail} balance ₹{available:,.2f} < required ₹{amount:,.2f}",
            "tried_rails": tried,
            "audit_log": [
                f"[EXECUTE] Rail={rail} -> INSUFFICIENT_FUNDS "
                f"(Available: ₹{available:,.2f}, Required: ₹{amount:,.2f})"
            ],
        }

    # Deduct balance on success
    balances[rail] = round(available - amount, 2)
    return {
        "balances": balances,
        "last_error_code": "SUCCESS",
        "last_raw_response": f"200 OK - Settled ₹{amount:,.2f} via {rail}",
        "tried_rails": tried,
        "audit_log": [
            f"[EXECUTE] Rail={rail} -> SUCCESS (Remaining {rail} balance: ₹{balances[rail]:,.2f})"
        ],
    }


# ==============================================================================
# Node 3: Deterministic Router (Hot Path - Zero LLM Latency)
# ==============================================================================
def deterministic_router_node(state: PaymentState) -> dict:
    code = state["last_error_code"]
    rail = state["current_rail"]
    retries = state["retry_count"]
    next_rail = _next_untried_rail(state["tried_rails"])

    if code == "SUCCESS":
        switched = len(state["tried_rails"]) > 1
        msg = (
            f"Payment of ₹{state['amount']:,.2f} succeeded via {rail} "
            f"(customer-approved fallback after {state['tried_rails'][0]} failed)."
            if switched
            else f"Payment of ₹{state['amount']:,.2f} succeeded via {rail}."
        )
        return {
            "status": "SUCCESS",
            "route_decision": "END_SUCCESS",
            "user_notification": msg,
            "audit_log": [f"[ROUTER] Deterministic -> END_SUCCESS on {rail}"],
        }

    if code in {"GATEWAY_TIMEOUT", "IMMEDIATE_RETRY"}:
        if retries < state["max_retries"]:
            time.sleep(0.2)
            return {
                "retry_count": retries + 1,
                "route_decision": "RETRY_SAME_RAIL",
                "audit_log": [f"[ROUTER] Deterministic -> RETRY_SAME_RAIL ({code})"],
            }
        if next_rail:
            return {
                "status": "REQUIRES_USER_ACTION",
                "permission_required_rail": next_rail,
                "route_decision": "END_FAIL",
                "user_notification": (
                    f"Payment on {rail} could not be completed after retries. "
                    f"Please approve routing to {next_rail}, or cancel."
                ),
                "audit_log": [
                    f"[ROUTER] Permission required -> Retries exhausted on {rail}; proposed rail={next_rail}"
                ],
            }

    if code == "INSUFFICIENT_FUNDS" and next_rail:
        return {
            "status": "REQUIRES_USER_ACTION",
            "permission_required_rail": next_rail,
            "route_decision": "END_FAIL",
            "user_notification": (
                f"{rail} has insufficient balance. Please approve routing "
                f"the payment to {next_rail}, or cancel."
            ),
            "audit_log": [
                f"[ROUTER] Permission required -> Insufficient balance on {rail}; proposed rail={next_rail}"
            ],
        }

    return {
        "route_decision": "LLM_DIAGNOSE",
        "audit_log": [f"[ROUTER] Escalating to LLM Agent (code={code}, next_rail={next_rail})"],
    }


# ==============================================================================
# Node 4: Switch Payment Rail
# ==============================================================================
def switch_rail_node(state: PaymentState) -> dict:
    next_rail = _next_untried_rail(state["tried_rails"])
    return {
        "current_rail": next_rail,
        "retry_count": 0,
        "audit_log": [f"[SWITCH_RAIL] Switched rail: {state['current_rail']} -> {next_rail}"],
    }


# ==============================================================================
# Node 5: LLM Diagnostic & Fallback Notification Agent (Cold Path)
# ==============================================================================
def _invoke_llm(state: PaymentState) -> DiagnosticResult:
    api_key = os.getenv("GOOGLE_API_KEY")
    next_rail = _next_untried_rail(state["tried_rails"])

    if api_key:
        from langchain_google_genai import ChatGoogleGenerativeAI

        llm = ChatGoogleGenerativeAI(model="gemini-2.5-flash", temperature=0)
        structured_llm = llm.with_structured_output(DiagnosticResult)
        prompt = (
            "Diagnose this payment failure and write a short, friendly customer message.\n"
            f"Amount: ₹{state['amount']:,.2f}\n"
            f"Failed Rail: {state['current_rail']}\n"
            f"Tried Rails: {state['tried_rails']}\n"
            f"Next Available Rail: {next_rail}\n"
            f"Error Code: {state['last_error_code']}\n"
            f"Raw Error: {state['last_raw_response']}\n"
            "Rule: Never expose raw ISO codes or internal jargon to the customer."
        )
        return structured_llm.invoke(prompt)

    # Built-in offline fallback when GOOGLE_API_KEY is not set
    if state["last_error_code"] == "ERR_ISO8583_91_HSM_DESYNC" and next_rail:
        return DiagnosticResult(
            root_cause_summary="Card network HSM key mismatch (isolated to card rail).",
            should_try_next_rail=True,
            user_notification=(
                f"Your card network hit a temporary technical issue. "
                f"Permission is required before routing to {next_rail}."
            ),
        )

    return DiagnosticResult(
        root_cause_summary="All configured payment methods (Card, UPI, Wallet) lack sufficient balance or failed.",
        should_try_next_rail=False,
        user_notification=(
            f"We couldn't complete your ₹{state['amount']:,.2f} payment because none of your "
            f"available payment methods ({', '.join(state['tried_rails'])}) had enough balance. "
            "Please top up a payment method or remove an item from your cart."
        ),
    )


def llm_diagnose_node(state: PaymentState) -> dict:
    result = _invoke_llm(state)
    next_rail = _next_untried_rail(state["tried_rails"])

    if result.should_try_next_rail and next_rail:
        return {
            "status": "REQUIRES_USER_ACTION",
            "permission_required_rail": next_rail,
            "llm_diagnosis": result.root_cause_summary,
            "user_notification": result.user_notification,
            "route_decision": "END_FAIL",
            "audit_log": [
                f"[LLM_AGENT] Diagnosis: {result.root_cause_summary} -> Permission required for {next_rail}"
            ],
        }

    return {
        "status": "REQUIRES_USER_ACTION",
        "llm_diagnosis": result.root_cause_summary,
        "user_notification": result.user_notification,
        "route_decision": "END_FAIL",
        "audit_log": [f"[LLM_AGENT] Diagnosis: {result.root_cause_summary} -> Terminal"],
    }


# ==============================================================================
# Compile Graph
# ==============================================================================
def build_payment_agent():
    builder = StateGraph(PaymentState)

    builder.add_node("guardrail_check", guardrail_check_node)
    builder.add_node("execute_payment", execute_payment_node)
    builder.add_node("deterministic_router", deterministic_router_node)
    builder.add_node("switch_rail", switch_rail_node)
    builder.add_node("llm_diagnose", llm_diagnose_node)

    builder.add_edge(START, "guardrail_check")
    builder.add_conditional_edges(
        "guardrail_check",
        lambda s: s["route_decision"],
        {"PROCEED": "execute_payment", "END_FAIL": END},
    )
    builder.add_edge("execute_payment", "deterministic_router")
    builder.add_conditional_edges(
        "deterministic_router",
        lambda s: s["route_decision"],
        {
            "END_SUCCESS": END,
            "RETRY_SAME_RAIL": "execute_payment",
            "SWITCH_RAIL": "switch_rail",
            "LLM_DIAGNOSE": "llm_diagnose",
            "END_FAIL": END,
        },
    )
    builder.add_edge("switch_rail", "execute_payment")
    builder.add_edge("llm_diagnose", END)
    return builder.compile()