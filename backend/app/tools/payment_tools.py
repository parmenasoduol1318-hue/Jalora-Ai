"""Payment tools (A§ payments & travel).

`send_payment` is a STRICT action and requires explicit user approval. Mock
receipts are simulations; Jalora reports them as such and does not claim money
was moved.
"""
from __future__ import annotations

from app.context import get_tool_context
from app.errors import ToolResult
from app.services import payments
from app.tools.base import PermissionLevel, registry


def _user_id() -> str:
    return get_tool_context().user_id


async def send_payment(recipient: str, amount: float, currency: str = "usd",
                       description: str = "") -> ToolResult:
    """Request a payment to a recipient.

    Live payments are unavailable until Jalora can verify the recipient
    destination. Mock mode returns a simulation and moves no money.
    """
    if not recipient or not str(recipient).strip():
        return ToolResult.fail(
            "INVALID_RECIPIENT", "A recipient is required.",
            message="Provide a recipient (phone, email, name, or account id).",
        )
    try:
        receipt = await payments.send_payment(
            user_id=_user_id(),
            recipient=recipient,
            amount=amount,
            currency=currency,
            description=description,
        )
    except payments.PaymentError as exc:
        return ToolResult.fail(exc.code, exc.detail, message=exc.detail)
    if receipt.provider == "mock":
        return ToolResult.ok(
            f"SIMULATED payment only: no money was moved. "
            f"Would pay {receipt.amount} {receipt.currency} to {receipt.to}.",
            receipt.as_dict(),
        )
    if receipt.status != "succeeded":
        return ToolResult.fail(
            "PAYMENT_NOT_COMPLETED",
            f"The provider reported payment status {receipt.status}; "
            "no successful payment is confirmed.",
            data=receipt.as_dict(),
        )
    return ToolResult.ok(
        f"The provider confirmed payment of {receipt.amount} "
        f"{receipt.currency} to {receipt.to}.",
        receipt.as_dict(),
    )


registry.register(send_payment, permission=PermissionLevel.STRICT,
                  category="payments", requires_internet=True,
                  tags=["payments", "external"])
