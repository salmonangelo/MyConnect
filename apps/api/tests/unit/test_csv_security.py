from app.services.csv_security import (
    has_formula_prefix,
    rows_to_safe_csv_bytes,
    sanitize_export_cell,
    sanitize_import_text,
)


def test_formula_injection_detection_and_sanitization():
    assert has_formula_prefix("=CMD|'/C calc'!A0") is True
    assert has_formula_prefix("  +SUM(1,2)") is True
    assert has_formula_prefix("\t@HYPERLINK(\"http://evil\")") is True
    assert has_formula_prefix("-1+1") is True
    assert has_formula_prefix("Aarav Sharma") is False

    assert sanitize_import_text("=1+1") == "'=1+1"
    assert sanitize_import_text("  +cmd") == "'+cmd"
    assert sanitize_import_text("+919876543210", allow_leading_plus_phone=True) == "+919876543210"

    assert sanitize_export_cell("=2+2") == "'=2+2"
    assert sanitize_export_cell("line1\n=2+2") == "line1\n'=2+2"

    csv_bytes = rows_to_safe_csv_bytes(["Name", "Phone"], [["=EVIL()", "+919876543210"]])
    decoded = csv_bytes.decode("utf-8")
    assert "\"'=EVIL()\"" in decoded
    assert "\"'+919876543210\"" in decoded
