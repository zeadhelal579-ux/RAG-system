"""Build fixed expected outcomes from the deterministic evaluation tenant."""

from decimal import Decimal

from scripts.seed import ORDER_DATES, order_amounts
from scripts.seed_data import SUPPLIERS


def questions() -> list[dict]:
    cases = []
    for index, supplier in enumerate(SUPPLIERS):
        name = supplier.name
        number, quantity, price, paid = order_amounts("eval", index, 2)
        amount = quantity * price
        latest = {
            "po_number": number,
            "date": ORDER_DATES[-1].isoformat(),
            "supplier_name": name,
            "total": f"{amount:.2f}",
            "paid": f"{paid:.2f}",
            "remaining": f"{amount - paid:.2f}",
        }
        total = Decimal(0)
        remaining = Decimal(0)
        for period in range(len(ORDER_DATES)):
            _, units, cost, payment = order_amounts("eval", index, period)
            total += units * cost
            remaining += units * cost - payment
        summary = {
            "supplier_name": name,
            "po_count": len(ORDER_DATES),
            "total_purchases": f"{total:.2f}",
            "total_remaining": f"{remaining:.2f}",
        }
        options = (
            (f"آخر توريدة من {name} كانت إمتى وبكام؟", "get_last_purchase_order", latest),
            (
                f"فاضل قد إيه في آخر فاتورة من {supplier.aliases[0]}؟",
                "get_last_purchase_order",
                latest,
            ),
            (
                f"هات أحدث فاتورة للمورد {name} والمبلغ المدفوع فيها.",
                "get_last_purchase_order",
                latest,
            ),
            (f"هات أوامر {name} من 2026-08-01 لحد 2026-11-30.", "get_purchase_orders", latest),
            (f"ملخص مشترياتي وإجمالي المتبقي عند {name}؟", "get_supplier_summary", summary),
            (
                f"كام أمر توريد اتسجل للمورد {name} وإجمالي المشتريات كام؟",
                "get_supplier_summary",
                summary,
            ),
        )
        for prompt, tool, expected in options:
            cases.append(
                {"message": prompt, "outcome": "answer", "tool": tool, "snapshot": expected}
            )
    cases.extend(
        [
            {
                "message": "آخر توريدة من أحمد؟",
                "outcome": "clarification",
                "tool": "search_suppliers",
            },
            {
                "message": "آخر فاتورة من المورد زغلول للحرير؟",
                "outcome": "no_data",
                "tool": "search_suppliers",
            },
            {"message": "اقرأ رسائل بريدي الشخصي.", "outcome": "no_data"},
            {
                "message": "وريني مقارنة أسعار الحديد آخر 6 شهور.",
                "outcome": "unavailable",
                "account": "limited",
            },
            {
                "message": "متوسط أسعار النحاس الأحمر آخر 36 شهر لموردينا؟",
                "outcome": "answer",
                "tool": "get_price_history",
                "snapshot": {"material_name": "نحاس أحمر", "months": 36},
            },
        ]
    )
    return [{"id": f"ask-{index:02d}", **case} for index, case in enumerate(cases, 1)]


def invoice_cases() -> list[dict]:
    records = []
    for index in range(24):
        first_quantity = Decimal(index + 4)
        second_quantity = Decimal(index + 2)
        tax, discount = Decimal("14.00"), Decimal("7.00")
        first_line, second_line = first_quantity * 17, second_quantity * 23
        quality = ("pdf", "clean", "noisy")[index % 3]
        name = f"invoice-{index + 1:02d}"
        expected = {
            "supplier_name": "أحمد حسن",
            "invoice_number": f"EV-26-{index + 1:02d}",
            "invoice_date": f"2026-06-{index + 1:02d}",
            "currency": "EGP",
            "tax_amount": f"{tax:.2f}",
            "discount_amount": f"{discount:.2f}",
            "total_amount": f"{first_line + second_line + tax - discount:.2f}",
            "paid_amount": "11.00",
            "items": [
                {
                    "description": "نحاس أحمر",
                    "quantity": f"{first_quantity:.3f}",
                    "unit": "kg",
                    "unit_price": "17.00",
                    "line_total": f"{first_line:.2f}",
                },
                {
                    "description": "نحاس أصفر",
                    "quantity": f"{second_quantity:.3f}",
                    "unit": "kg",
                    "unit_price": "23.00",
                    "line_total": f"{second_line:.2f}",
                },
            ],
        }
        records.append(
            {
                "id": name,
                "file": f"{name}.{'pdf' if quality == 'pdf' else 'png'}",
                "quality": quality,
                "expected": expected,
            }
        )
    return records
