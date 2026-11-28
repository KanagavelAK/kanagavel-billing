"""Made-up bill data for tests and demos. No real company details."""

from datetime import date
from decimal import Decimal

from app.billing.amount_words import amount_in_words
from app.billing.gst import compute_gst, is_intra_state
from app.excel.document import BusinessProfile, InvoiceDocument, LineItem, Party

BUSINESS = BusinessProfile(
    name="Demo Enterprises",
    address="No 1, Sample Street, Chennai-600001",
    email="www.demo-enterprises@example.com",
    phone="9000000001, 9000000002",
    gstin="33ABCDE1234F1Z5",
)

TN_COMPANY = Party(
    name="M/S.SAMPLE TRADERS",
    address_lines=("No 10, Test Road,", "Guindy Industrial Estate,", "Chennai-600032"),
    state="Tamil Nadu",
    gstin="33PQRST6789K1Z2",
)

# The third line is too long for the receiver's box: it has to carry on in the next row.
LONG_ADDRESS_COMPANY = Party(
    name="SAMPLE CONTAINERS PRIVATE LIMITED",
    address_lines=(
        "F-9,DEMO INDUSTRIAL PARK, NORTHFIELD VILLAGE,",
        "LAKEVIEW POST,",
        "STATE: SAMPLEPURAM DIST (TN), STATE CODE:TAMILNADU:600123",
    ),
    state="Tamil Nadu",
    gstin="33AAACX1234P1Z6",
)

KA_COMPANY = Party(
    name="M/S.EXAMPLE PACKAGING LLP",
    address_lines=("Plot no:X 12,", "Peenya industrial area,", "Bengaluru-560058"),
    state="Karnataka",
    gstin="29LMNOP4321Q1Z9",
)


def make_invoice(party: Party, items: list[LineItem], invoice_no: str = "001") -> InvoiceDocument:
    gst = compute_gst(
        (item.amount for item in items),
        intra_state=is_intra_state(BUSINESS.gstin, party.gstin),
    )
    return InvoiceDocument(
        invoice_no=invoice_no,
        invoice_date=date(2026, 3, 2),
        business=BUSINESS,
        bill_to=party,
        ship_to=party,
        items=tuple(items),
        subtotal=gst.subtotal,
        tax_lines=gst.tax_lines,
        total=gst.total,
        amount_in_words=amount_in_words(gst.total),
    )


ONE_SERVICE = [
    LineItem(
        description="Printing machine maintenance service charges",
        hsn_sac="9987",
        amount=Decimal("25000"),
    ),
]

TWELVE_ITEMS = [
    LineItem(
        description=f"Spare part {i}",
        hsn_sac="8443",
        qty=Decimal(i),
        unit="Nos",
        rate=Decimal("150"),
        amount=Decimal(150 * i),
    )
    for i in range(1, 13)
]
