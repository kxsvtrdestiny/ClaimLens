import re
from decimal import Decimal, InvalidOperation, localcontext

from app.schemas.verification import RuleResult
from app.services.claims import normalize_literal

# Known lexical units only. Avoid consuming adjacent verbs or labels as units.
UNIT = (
    r"%|％|百分点|千克|公斤|毫克|微克|克|千米|厘米|毫米|米|毫升|升|摄氏度|℃|"
    r"小时|分钟|秒钟|秒|天|日|周|月|年|轮|次|份|个|人|例|组|条|"
    r"(?:kg|mg|g|km|cm|mm|mL|L|m|s|h|ms|GB|MB|°C)\b"
)
NUMBER = r"[+-]?(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?"
QUANTITY = re.compile(
    rf"(?<![\w.])(?P<value>{NUMBER})(?:\s*(?P<unit>{UNIT}))?|"
    rf"(?<=[\u3400-\u9fff])(?P<cjk>{NUMBER})(?:\s*(?P<cjk_unit>{UNIT}))?"
)
CONDITION_UNITS = {"年", "月", "日", "小时", "分钟", "秒钟", "秒", "天", "周", "轮", "次"}
UNIT_ALIASES = {"％": "%", "公斤": "千克", "摄氏度": "℃", "°C": "℃", "kg": "千克", "g": "克"}

UNIT_SCALE = {
    "千克": ("mass", Decimal("1000")),
    "克": ("mass", Decimal("1")),
    "mg": ("mass", Decimal("0.001")),
    "毫克": ("mass", Decimal("0.001")),
    "微克": ("mass", Decimal("0.000001")),
    "米": ("length", Decimal("1")),
    "m": ("length", Decimal("1")),
    "厘米": ("length", Decimal("0.01")),
    "cm": ("length", Decimal("0.01")),
    "毫米": ("length", Decimal("0.001")),
    "mm": ("length", Decimal("0.001")),
    "千米": ("length", Decimal("1000")),
    "km": ("length", Decimal("1000")),
}


def quantity_parts(text):
    values = []
    offset = 0
    pieces = []
    for match in QUANTITY.finditer(text):
        value = match["value"] or match["cjk"]
        unit = match["unit"] or match["cjk_unit"] or ""
        try:
            number = Decimal(value.replace(",", ""))
        except InvalidOperation:
            continue
        if abs(number.adjusted()) > 1000:
            continue
        pieces.extend([text[offset : match.start()], "#"])
        offset = match.end()
        values.append((number, UNIT_ALIASES.get(unit, unit)))
    pieces.append(text[offset:])
    template = normalize_literal("".join(pieces)).removesuffix("。").removesuffix(".")
    return template, values


def compare_quantities(claim, evidence_id, excerpt):
    left, expected = quantity_parts(claim)
    right, observed = quantity_parts(excerpt)
    if left != right or not expected or len(expected) != len(observed):
        return []
    results = []
    for (a, a_unit), (b, b_unit) in zip(expected, observed, strict=True):
        kind = "condition" if a_unit in CONDITION_UNITS and a_unit == b_unit else "number"
        left_scale = UNIT_SCALE.get(a_unit)
        right_scale = UNIT_SCALE.get(b_unit)
        with localcontext() as context:
            context.prec = max(len(a.as_tuple().digits), len(b.as_tuple().digits)) + 8
            equivalent = (
                left_scale is not None
                and right_scale is not None
                and left_scale[0] == right_scale[0]
                and a * left_scale[1] == b * right_scale[1]
            )
        results.append(
            RuleResult(
                kind=kind,
                result="match" if a == b or equivalent else "mismatch",
                expected=str(a),
                observed=str(b),
                evidence_id=evidence_id,
            )
        )
        if a_unit or b_unit:
            results.append(
                RuleResult(
                    kind="unit",
                    result="match" if a_unit == b_unit or equivalent else "mismatch",
                    expected=a_unit,
                    observed=b_unit,
                    evidence_id=evidence_id,
                )
            )
    return results
