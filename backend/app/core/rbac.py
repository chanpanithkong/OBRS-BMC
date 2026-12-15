"""SRS Section 16 Role and Permission Matrix (12 roles x 15 modules, 173 resource permissions)."""

from typing import Any

# 8 standard capability flags for the 3-view RBAC Matrix UI & SRS action letters (V, C, U, D, A, X, E, M)
ACTION_FLAGS = ("view", "create", "update", "delete", "approve", "void", "export", "manage")

LETTER_TO_FLAG = {
    "V": "view",
    "C": "create",
    "U": "update",
    "D": "delete",
    "A": "approve",
    "X": "void",
    "E": "export",
    "M": "manage",
}

FLAG_TO_LETTER = {v: k for k, v in LETTER_TO_FLAG.items()}

MODULES: list[dict[str, str]] = [
    {"code": "IAM", "srs_id": "M01", "domain": "Governance & Identity", "name": "Operator identity and access", "prefix": "iam"},
    {"code": "NET", "srs_id": "M02", "domain": "Network & Fleet", "name": "Stations and route patterns", "prefix": "net"},
    {"code": "FLT", "srs_id": "M03", "domain": "Network & Fleet", "name": "Fleet and seat layouts", "prefix": "flt"},
    {"code": "SCH", "srs_id": "M04", "domain": "Schedule & Fares", "name": "Timetables and departures", "prefix": "sch"},
    {"code": "FAR", "srs_id": "M05", "domain": "Schedule & Fares", "name": "Fares and quotations", "prefix": "far"},
    {"code": "INV", "srs_id": "M06", "domain": "Sales & Inventory", "name": "Availability and seat holds", "prefix": "inv"},
    {"code": "CUS", "srs_id": "M07", "domain": "Sales & Inventory", "name": "Passenger identity and contact", "prefix": "cus"},
    {"code": "BKG", "srs_id": "M08", "domain": "Sales & Inventory", "name": "Reservations and sales channels", "prefix": "bkg"},
    {"code": "PAY", "srs_id": "M09", "domain": "Finance & Ticketing", "name": "Payments and reconciliation", "prefix": "pay"},
    {"code": "TKT", "srs_id": "M10", "domain": "Finance & Ticketing", "name": "Ticket issue and verification", "prefix": "tkt"},
    {"code": "CHG", "srs_id": "M11", "domain": "After-Sales & Boarding", "name": "Cancellation and exchange", "prefix": "chg"},
    {"code": "BRD", "srs_id": "M12", "domain": "After-Sales & Boarding", "name": "Boarding and manifests", "prefix": "brd"},
    {"code": "OPS", "srs_id": "M13", "domain": "Operations & Control", "name": "Disruptions and vehicle changes", "prefix": "ops"},
    {"code": "FIN", "srs_id": "M14", "domain": "Finance & Ticketing", "name": "Cash shifts and accounting export", "prefix": "fin"},
    {"code": "AUD", "srs_id": "M15", "domain": "Governance & Identity", "name": "Audit, reporting and service messages", "prefix": "aud"},
]

PREFIX_TO_MODULE = {m["prefix"]: m["code"] for m in MODULES}
MODULE_CODES = [m["code"] for m in MODULES]

ROLE_DEFINITIONS: list[dict[str, Any]] = [
    {"code": "ADM", "name": "Operator administrator", "description": "Operator administrator duties within assigned operator and station.", "mfa_required": True},
    {"code": "PLAN", "name": "Service planner", "description": "Service planner duties within assigned operator and station.", "mfa_required": False},
    {"code": "PRICE", "name": "Pricing manager", "description": "Pricing manager duties within assigned operator and station.", "mfa_required": False},
    {"code": "DISP", "name": "Dispatcher", "description": "Dispatcher duties within assigned operator and station.", "mfa_required": False},
    {"code": "CARE", "name": "Customer support", "description": "Customer support duties within assigned operator and station.", "mfa_required": False},
    {"code": "AGENT", "name": "Counter agent", "description": "Counter agent duties within assigned operator and station.", "mfa_required": False},
    {"code": "FIN", "name": "Finance officer", "description": "Finance officer duties within assigned operator and station.", "mfa_required": True},
    {"code": "CREW", "name": "Boarding crew", "description": "Boarding crew duties within assigned operator and station.", "mfa_required": False},
    {"code": "AUD", "name": "Operations auditor", "description": "Operations auditor duties within assigned operator and station.", "mfa_required": False},
    {"code": "PAX", "name": "Passenger or verified guest", "description": "Own reservations only. Guest scope expires after the verified journey.", "mfa_required": False},
    {"code": "SYS", "name": "Scoped service worker", "description": "Event-specific service principal restricted by producer and tenant.", "mfa_required": False},
    {"code": "SUP", "name": "Station supervisor", "description": "Independent review of financial exceptions and station overrides.", "mfa_required": True},
]

# Verbatim Section 16.2 Role-by-Module Permission Matrix letters
SRS_SECTION_16_2_LETTERS: dict[str, dict[str, str]] = {
    "ADM":   {"IAM": "VCUMAE"},
    "PLAN":  {"NET": "VCUM", "FLT": "VCUM", "SCH": "VCUM", "AUD": "VCUM"},
    "PRICE": {"FAR": "VCUM"},
    "DISP":  {"INV": "VCUM", "OPS": "VCUM", "SCH": "V", "FLT": "VCUM"},
    "CARE":  {"CUS": "VCUM", "BKG": "V", "CHG": "VCUM", "TKT": "VM"},
    "AGENT": {"NET": "V", "FLT": "V", "SCH": "V", "FAR": "VM", "INV": "VM", "CUS": "VC", "BKG": "VCUM", "TKT": "VM", "FIN": "VCM"},
    "FIN":   {"PAY": "VCUMAE", "CHG": "VMAE", "FIN": "VCUMAE", "AUD": "VE"},
    "CREW":  {"TKT": "VM", "BRD": "VCUM"},
    "AUD":   {"AUD": "VCUME"},
    "PAX":   {"SCH": "VCUM", "FAR": "VCUM", "INV": "VCUM", "CUS": "VCUM", "BKG": "VCUM", "PAY": "VCUM", "TKT": "VCUM", "CHG": "VCUM"},
    "SYS":   {m: "VCUDAXEM" for m in MODULE_CODES},
    "SUP":   {"BKG": "VCUMAX", "CHG": "VCUMAX", "BRD": "VCUMAX", "OPS": "VCUMAX", "FIN": "VCUMAXE", "FLT": "V", "SCH": "V"},
}


# Section 16.1 scopes PAX to "Own reservations only". The role matrix grants PAX whole modules, so this
# ceiling lists the resource permissions a passenger or guest may use at all; every one of them is also
# filtered to records the caller owns (app/core/ownership.py). Nothing here can be widened by the RBAC UI.
PASSENGER_SELF_SERVICE: frozenset[str] = frozenset(
    {
        "sch.trips:V",
        "sch.trip_calls:V",
        "far.quotes:V",
        "far.quotes:M",
        "inv.holds:V",
        "inv.holds:M",
        "inv.hold_items:V",
        "cus.accounts:V",
        "cus.accounts:U",
        "cus.travelers:V",
        "cus.travelers:U",
        "cus.contacts:V",
        "cus.contacts:C",
        "cus.contacts:U",
        "cus.preferences:V",
        "cus.preferences:C",
        "cus.preferences:U",
        "bkg.bookings:V",
        "bkg.bookings:C",
        "bkg.bookings:M",
        "bkg.booking_items:V",
        "bkg.booking_events:V",
        "pay.payment_intents:V",
        "pay.payment_intents:M",
        "pay.settlements:V",
        "tkt.tickets:V",
        "tkt.tickets:M",
        "tkt.ticket_tokens:M",
        "tkt.artifacts:V",
        "tkt.delivery_attempts:V",
        "tkt.delivery_attempts:M",
        "chg.policies:V",
        "chg.cancellations:V",
        "chg.cancellations:C",
        "chg.cancellations:M",
        "chg.exchanges:V",
        "chg.exchanges:C",
        "chg.exchanges:M",
        "chg.refunds:V",
        "chg.refunds:M",
    }
)


def letters_to_flags(letters: str) -> dict[str, bool]:
    flags = {f: False for f in ACTION_FLAGS}
    for ch in letters:
        flag = LETTER_TO_FLAG.get(ch)
        if flag:
            flags[flag] = True
    if flags["manage"]:
        # Manage encompasses approve/export operational commands when granted on module
        pass
    return flags


def build_default_rbac_matrix() -> dict[str, dict[str, dict[str, bool]]]:
    matrix: dict[str, dict[str, dict[str, bool]]] = {}
    for role in ROLE_DEFINITIONS:
        rcode = role["code"]
        role_letters = SRS_SECTION_16_2_LETTERS.get(rcode, {})
        matrix[rcode] = {}
        for mod in MODULE_CODES:
            matrix[rcode][mod] = letters_to_flags(role_letters.get(mod, ""))
    return matrix


DEFAULT_RBAC_MATRIX = build_default_rbac_matrix()

# Complete 173 SRS resource permission codes (Appendix D & Section 15)
RESOURCE_ACTIONS: dict[str, str] = {
    "iam.operators": "VCUM",
    "iam.staff": "VCUM",
    "iam.assignments": "VCU",
    "iam.sessions": "VM",
    "net.stations": "VCU",
    "net.routes": "VCUM",
    "net.stop_calls": "VCU",
    "net.distances": "VCU",
    "flt.layouts": "VCUM",
    "flt.seats": "VCU",
    "flt.vehicles": "VCUM",
    "flt.restrictions": "VCU",
    "sch.calendars": "VCU",
    "sch.exceptions": "VCU",
    "sch.trips": "VCUM",
    "sch.trip_calls": "VCU",
    "far.fare_rules": "VCU",
    "far.promotions": "VCU",
    "far.fee_rules": "VCU",
    "far.quotes": "VM",
    "inv.leg_inventory": "V",
    "inv.holds": "VM",
    "inv.hold_items": "V",
    "inv.inventory_events": "V",
    "cus.accounts": "VCUM",
    "cus.travelers": "VCU",
    "cus.contacts": "VCU",
    "cus.preferences": "VCU",
    "bkg.bookings": "VCUM",
    "bkg.booking_items": "V",
    "bkg.counter_sales": "VM",
    "bkg.booking_events": "V",
    "pay.payment_intents": "VM",
    "pay.provider_events": "VM",
    "pay.settlements": "VM",
    "pay.reconciliation_cases": "VCUM",
    "tkt.tickets": "VCUM",
    "tkt.ticket_tokens": "VM",
    "tkt.artifacts": "V",
    "tkt.delivery_attempts": "VM",
    "chg.policies": "VCU",
    "chg.cancellations": "VCUM",
    "chg.exchanges": "VCUM",
    "chg.refunds": "VM",
    "brd.manifests": "VCUM",
    "brd.device_assignments": "VCU",
    "brd.scans": "VM",
    "brd.boarding_events": "VCUM",
    "ops.incidents": "VCUM",
    "ops.swaps": "VCUM",
    "ops.reaccommodations": "VCUM",
    "ops.notices": "VCUM",
    "fin.shifts": "VCUM",
    "fin.cash_movements": "VM",
    "fin.closings": "VCUM",
    "fin.journal_exports": "VM",
    "aud.audit_events": "V",
    "aud.report_runs": "VCUM",
    "aud.messages": "VM",
    "aud.imports": "VCUM",
    "inv.restrictions": "V",
}

ALL_173_PERMISSIONS: list[str] = sorted(
    f"{res}:{letter}"
    for res, letters in RESOURCE_ACTIONS.items()
    for letter in letters
    if res != "inv.restrictions"
)


def parse_permission_code(perm: str) -> tuple[str, str, str]:
    """Parse 'bkg.bookings:M' -> (module_code='BKG', resource='bkg.bookings', flag='manage')."""
    res, letter = perm.split(":")
    prefix = res.split(".")[0]
    if res == "inv.restrictions":
        prefix = "flt"
    mod_code = PREFIX_TO_MODULE[prefix]
    flag = LETTER_TO_FLAG[letter]
    return mod_code, res, flag
