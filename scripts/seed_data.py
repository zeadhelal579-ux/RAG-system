"""Define deterministic fictional companies, accounts, and purchasing examples."""

from dataclasses import dataclass
from uuid import NAMESPACE_URL, uuid5

from app.core.contract import ROLE_PRESETS, Permission


def key(name: str):
    return uuid5(NAMESPACE_URL, f"bayan/v1/seed/{name}")


@dataclass(frozen=True)
class SupplierSeed:
    name: str
    aliases: tuple[str, ...]


SUPPLIERS = (
    SupplierSeed("أحمد حسن", ("عم أحمد النحاس", "أحمد بتاع النحاس")),
    SupplierSeed("أحمد سعيد", ("أحمد بتاع الحديد",)),
    SupplierSeed("منى عادل", ("منى للألومنيوم",)),
    SupplierSeed("مؤسسة النور", ("النور للمواسير",)),
    SupplierSeed("وليد عمر", ("وليد للصلب",)),
)
MATERIALS = (
    ("نحاس أحمر", "kg"),
    ("نحاس أصفر", "kg"),
    ("حديد", "kg"),
    ("ألومنيوم", "kg"),
    ("مواسير", "unit"),
)
ACCOUNTS = {
    "owner": ("مريم عادل", "manager", list(Permission)),
    "reviewer": ("سارة حسن", "reviewer", ROLE_PRESETS["reviewer"]),
    "manager": ("أحمد خالد", "manager", ROLE_PRESETS["manager"]),
    "approver": ("نهى علي", "approver", ROLE_PRESETS["approver"]),
    "limited": ("علي سالم", "limited", ROLE_PRESETS["limited"]),
}
COMPANIES = {
    "copper": "النحاس للتوريدات",
    "nile": "النيل للصناعات",
    "eval": "شركة بيان للتقييم الاصطناعي",
}
