import pytest

from app import research_us_breakdown as us


@pytest.mark.parametrize(
    "key,selector,groups", [("us-cpi", "cpipress1", us.CPI), ("us-ppi", "ppi_nrtable1", us.PPI)]
)
def test_price_units_and_month(key, selector, groups):
    rows = []
    for group in groups.values():
        for code in group:
            cells = (
                [code, "", "", "", "", "3.7"]
                if key == "us-cpi"
                else ["", code[:2], code[2:], "", "3.7", ""]
            )
            cells.extend(["0", "0", "0", "−0.1"])
            rows.append("<tr>" + "".join(f"<td>{v}</td>" for v in cells) + "</tr>")
    raw = (
        f'<table id="{selector}"><caption>Table 1. November 2026</caption>'
        "<tr><th>Unadjusted Seasonally adjusted</th></tr>"
        f"{''.join(rows)}</table>"
    ).encode()
    row = us.prices(key, raw)
    assert row["date"] == "2026-11-01"
    assert row["groups"]["总览"][key[3:].upper()] == ["3.7", "-0.1"]
    with pytest.raises(ValueError, match="units"):
        us.prices(key, raw.replace(b"Unadjusted", b""))
    assert us.number("0.0") == "0.0"
    assert us.number("—") is None


def test_ism_release_validation():
    labels = [
        "services PMI",
        "business activity",
        "new orders",
        "employment",
        "supplier deliveries",
        "inventories",
        "prices",
        "backlog of orders",
        "new export orders",
        "imports",
        "inventory sentiment",
    ]
    rows = "".join(f"<tr><td>{label}</td><td>50.0</td><td>49.0</td></tr>" for label in labels)
    raw = f"<table><caption>Services at a glance November 2026</caption>{rows}</table>".encode()
    assert us.ism(raw, "2026-11-01", "services")["服务业 PMI"] == ["50.0"]
    with pytest.raises(ValueError, match="mismatch"):
        us.ism(raw, "2026-10-01", "services")
    with pytest.raises(ValueError, match="mismatch"):
        us.ism(raw, "2026-11-01", "manufacturing")
    with pytest.raises(ValueError, match="partial"):
        us.ism(raw.replace(b"new orders", b"unknown"), "2026-11-01", "services")
