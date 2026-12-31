"""Render Arabic facts directly from their exact snapshot fields and units."""

from app.api.schemas.chat import Clarification
from app.services.conversation_service import Answer
from app.tools.base import MAX_SOURCES, ToolResult

NO_DATA = "لم أجد بيانات كافية للإجابة على السؤال."
UNAVAILABLE = "البيانات المطلوبة تحتاج إلى صلاحية غير متاحة في حسابك."


def clarify(result: ToolResult) -> Answer:
    subject = "مورد" if result.candidate_kind == "supplier" else "خامة"
    question = f"تقصد أي {subject}؟"
    return Answer(
        question,
        [],
        Clarification(
            kind=result.candidate_kind,
            question=question,
            options=result.candidates,
        ),
    )


def render(results: list[tuple[str, ToolResult]], model_text: str) -> Answer:
    paragraphs = []
    sources = {}
    for name, result in results:
        if result.status != "ok" or not result.sources:
            continue
        fresh = [source for source in result.sources if (source.type, source.id) not in sources]
        if not fresh or len(sources) == MAX_SOURCES:
            continue
        available = fresh[: MAX_SOURCES - len(sources)]
        for source in available:
            sources[(source.type, source.id)] = source
        if name == "get_purchase_orders":
            data = result.data
            paragraphs.append(
                f"عدد توريدات {data['supplier_name']} من {data['date_from']} إلى {data['date_to']}: {data['count']}.\n"
                + "\n".join(order_line(source.snapshot, short=True) for source in available),
            )
        elif name == "get_last_purchase_order":
            paragraphs.append(order_line(available[0].snapshot))
        elif name == "get_supplier_summary":
            paragraphs.append(supplier_summary(available[0].snapshot, result.truncated))
        elif name == "get_price_history":
            paragraphs.append(price_history(available[0].snapshot, result.truncated))
    if paragraphs:
        return Answer("\n\n".join(paragraphs), list(sources.values()))
    return Answer(UNAVAILABLE if model_text.strip() == "UNAVAILABLE" else NO_DATA, [])


def order_line(data: dict, *, short: bool = False) -> str:
    currency = data["currency"]
    text = (
        f"توريدة {data['supplier_name']} رقم {data['po_number']} بتاريخ {data['date']}."
        f" الإجمالي {data['total']} {currency}، المدفوع {data['paid']} {currency}،"
        f" والمتبقي {data['remaining']} {currency}."
    )
    if short:
        return text
    for item in data["items"]:
        text += (
            f"\n- {item['material_name']}: {item['quantity']} {item['unit']} بسعر"
            f" {item['unit_price']} {currency} لكل {item['unit']}."
        )
    return text


def supplier_summary(data: dict, truncated: bool) -> str:
    currency = data["currency"]
    rows = [
        f"- {item['material_name']}: {item['avg_unit_price']} {currency} لكل {item['unit']}."
        for item in data["materials"]
    ]
    return (
        f"عدد توريدات {data['supplier_name']}: {data['po_count']}."
        f" إجمالي المشتريات {data['total_purchases']} {currency}،"
        f" والمتبقي {data['total_remaining']} {currency}."
        + ("\nمتوسط الأسعار:\n" + "\n".join(rows) if rows else "")
        + ("\nتوجد خامات أخرى." if truncated else "")
    )


def price_history(data: dict, truncated: bool) -> str:
    rows = [
        f"- {row['month']} | {row['supplier_name']}: {row['avg_unit_price']} {data['currency']} لكل {data['unit']}."
        for row in data["series"]
    ]
    return (
        f"متوسط سعر {data['material_name']} خلال آخر {data['months']} شهر:\n"
        + "\n".join(rows)
        + ("\nتوجد نتائج أخرى." if truncated else "")
    )
