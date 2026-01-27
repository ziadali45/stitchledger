"""Shared CLI test helpers: run the real entry point, assert outcomes."""

from __future__ import annotations

import contextlib
import io
import json
from collections.abc import Callable
from pathlib import Path

import pytest

from stitchledger.cli import main
from stitchledger.engine import run_calc
from stitchledger.errors import StitchError
from stitchledger.specs import entity

PIPELINE_KINDS = (
    "due_work",
    "certificate_watch",
    "fabric_position",
    "capa_watch",
    "lc_watch",
    "fabric_test_watch",
    "finishing_watch",
    "dq_matrix",
    "dq_cartons",
    "dq_production",
    "dq_ship_window",
    "dq_shipment_quantity",
    "dq_carton_double_shipped",
    "dq_lc_share",
    "dq_booking_window",
    "dq_penalty_week",
    "dq_roll_inspected",
    "dq_reservation_roll",
    "dq_remnant_roll",
    "dq_bundle_cutplan",
    "dq_cutplan_order",
    "dq_finishing_defects",
    "dq_invoice_overpaid",
    "dq_debit_overpaid",
    "dq_inspection_sample",
    "dq_defect_total",
    "dq_rework_bundle",
    "dq_subcontract_received",
    "dq_certificate_window",
    "dq_capa_evidence",
    "dq_sample_window",
    "dq_tna_done",
    "dq_operator_efficiency",
    "dq_incentive_cap",
    "dq_bom_consumption",
    "dq_operation_smv",
    "dq_roll_length",
    "dq_trim_negative",
    "dq_carton_weight",
    "dq_invoice_dates",
    "dq_sample_decision",
    "dq_maintenance_window",
    "dq_meter_cost",
    "dq_label_serial",
    "dq_wash_result",
    "dq_amendment_change",
)


def refused_call(fn: Callable[..., object], *args: object, **kwargs: object) -> StitchError:
    """Call fn expecting a typed refusal; return the error for assertions."""
    with pytest.raises(StitchError) as caught:
        fn(*args, **kwargs)
    return caught.value


def assert_calc_case(
    name: str, params: dict[str, str], expected: dict[str, object], group: str | None = None
) -> None:
    """One calculator case: exact stated outcomes, group pinned if given.

    Case tables stay in each family test file; the assertion shape
    lives here once instead of being copied per family.
    """
    assert_calc_result = run_calc(name, params)
    if group is not None:
        assert assert_calc_result["group"] == group
    for key, value in expected.items():
        assert str(assert_calc_result[key]) == str(value), (name, key, assert_calc_result[key])


def assert_calc_refusal(name: str, params: dict[str, str], code: str = "out_of_range") -> None:
    """One calculator refusal: typed code, exit 2, never a bare crash.

    The code defaults to ``out_of_range`` (parameter validation);
    a refusal for another reason states its code explicitly.
    """
    error = refused_call(run_calc, name, params)
    assert error.code == code
    assert error.exit_code == 2


def calc_rows(
    *declared: str,
) -> list[tuple[str, dict[str, str], dict[str, object]]]:
    """Declared calculator case rows: header once, exact rows after.

    A header row states ``name|param,param``; each following row
    states ``value;value|field=expected;field=expected`` in declared
    parameter order (``~`` omits an optional parameter). Parameter
    names live once per calculator instead of repeating dict keys in
    every case, and a row whose value or expected count disagrees
    with its header refuses instead of silently misaligning.
    """
    cases: list[tuple[str, dict[str, str], dict[str, object]]] = []
    name = ""
    params: tuple[str, ...] = ()
    for row in declared:
        head, sep, tail = row.partition("|")
        if not sep or not head or not tail:
            raise ValueError(f"calc row must state header or values: {row!r}")
        if "=" not in tail:
            name, params = head, tuple(tail.split(","))
            if not name or not all(params):
                raise ValueError(f"calc header must name parameters: {row!r}")
            continue
        if not name:
            raise ValueError(f"calc row before any header: {row!r}")
        values = head.split(";")
        if len(values) != len(params):
            raise ValueError(f"{name}: {len(values)} values for {len(params)} parameters")
        expected: dict[str, object] = {}
        for pair in tail.split(";"):
            key, eq, value = pair.partition("=")
            if not eq or not key or key in expected:
                raise ValueError(f"{name}: bad expected field {pair!r}")
            expected[key] = value
        cases.append(
            (
                name,
                {
                    key: value
                    for key, value in zip(params, values, strict=True)
                    if value != "~"
                },
                expected,
            )
        )
    return cases


def refusal_rows(
    *declared: str,
) -> list[tuple[str, dict[str, str]] | tuple[str, dict[str, str], str]]:
    """Declared calculator refusal rows: ``name|param=value;...``.

    An optional third section states the refusal code when it is not
    the parameter-validation default. The parameter dict shape lives
    here once instead of repeating in every refusal row.
    """
    rows: list[tuple[str, dict[str, str]] | tuple[str, dict[str, str], str]] = []
    for row in declared:
        name, sep, rest = row.partition("|")
        params_text, code_sep, code = rest.partition("|")
        if not sep or not name or not params_text:
            raise ValueError(f"refusal row must state name and parameters: {row!r}")
        params: dict[str, str] = {}
        for pair in params_text.split(";"):
            key, eq, value = pair.partition("=")
            if not eq or not key or key in params:
                raise ValueError(f"{name}: bad refusal parameter {pair!r}")
            params[key] = value
        rows.append((name, params, code) if code_sep else (name, params))
    return rows


def calc_cases(
    cases: list[tuple[str, dict[str, str], dict[str, object]]], group: str | None = None
) -> Callable[[Callable[[], None]], Callable[..., None]]:
    """Parametrise a family case table through assert_calc_case once."""

    def decorate(fn: Callable[[], None]) -> Callable[..., None]:
        @pytest.mark.parametrize(("name", "params", "expected"), cases)
        def run(name: str, params: dict[str, str], expected: dict[str, object]) -> None:
            assert_calc_case(name, params, expected, group)

        run.__name__ = fn.__name__
        run.__qualname__ = fn.__qualname__
        return run

    return decorate


def calc_refusals(
    cases: list[tuple[str, dict[str, str]] | tuple[str, dict[str, str], str]],
) -> Callable[[Callable[[], None]], Callable[..., None]]:
    """Parametrise a family refusal table through assert_calc_refusal once.

    A two-element row omits the refusal code: parameter validation
    refuses as ``out_of_range`` unless a row states another code, so
    only the exceptional codes are spelled out in the tables.
    """
    normalized: list[tuple[str, dict[str, str], str]] = [
        (row[0], row[1], row[2] if len(row) > 2 else "out_of_range") for row in cases
    ]

    def decorate(fn: Callable[[], None]) -> Callable[..., None]:
        @pytest.mark.parametrize(("name", "params", "code"), normalized)
        def run(name: str, params: dict[str, str], code: str) -> None:
            assert_calc_refusal(name, params, code)

        run.__name__ = fn.__name__
        run.__qualname__ = fn.__qualname__
        return run

    return decorate


# Seeded factory codes, stated once: create() fills any of these fields
# the entity declares, so a setup row names only what differs from the
# seeded factory. A test whose subject is one of these fields passes it
# explicitly (an explicit value always wins over the default).
SEEDED_FIELDS: dict[str, object] = {
    "po_id": "PO-1",
    "style_id": "ST-100",
    "buyer_id": "B-01",
    "colour": "navy",
    "line_id": "L-1",
    "roll_id": "R-1",
    "cut_plan_id": "CP-1",
    "size": "M",
    "shade_lot": "S1",
    "fabric_code": "FAB-1",
    "meter_id": "ELEC-1",
    "machine_id": "M-1",
    "bundle_id": "BND-1",
    "operator_code": "OP-1",
    "recipe_id": "WR-1",
    "sample_id": "SMP-FIT",
    "scheme_id": "INC-STD",
    "finding_id": "FND-1",
    "inspection_id": "INS-F",
}

# Per-entity setup defaults: the values setup rows repeat across tests.
# They are setup conveniences, not spec defaults: a test whose subject
# is one of these fields passes it explicitly and always wins.
ENTITY_DEFAULTS: dict[str, dict[str, object]] = {
    "purchase-order": {
        "unit_price_cents": "6.25",
        "order_date": "2026-01-05",
        "ship_date": "2026-04-01",
    },
    "inspection": {"kind": "final", "lot_size": 1000},
    "carton": {"size_mix": "S:M:L 1:2:1"},
    "shipment": {"ship_date": "2026-04-01", "quantity": 1000, "method": "sea"},
    "machine": {"name": "Sewing machine 1", "kind": "sewing", "installed_date": "2026-01-01"},
    "sample": {"kind": "fit", "sent_date": "2026-01-12", "due_date": "2026-01-22"},
    "production-entry": {"entry_date": "2026-03-02", "hour": 9},
    "cost-actual": {"category": "fabric", "recorded_date": "2026-03-20"},
    "fabric-roll": {"width_cm": "180", "gsm": "180", "length_m": "100"},
    "invoice": {"issued_date": "2026-04-05", "due_date": "2026-05-20"},
    "label-batch": {"kind": "carton", "prefix": "CTN", "start_serial": 1, "label_count": 50},
    "barcode-assignment": {"upc_input": "03600029145"},
    "meter-reading": {"reading_date": "2026-02-28"},
    "wash-recipe": {
        "name": "Enzyme wash",
        "process": "enzyme",
        "liquor_ratio": "8",
        "temp_c": 60,
        "cycle_minutes": 45,
        "chemical_name": "cellulase",
        "dose_g_per_litre": "2.5",
    },
    "wash-batch": {"garment_weight_kg": "125"},
    "utility-meter": {
        "name": "Main electricity",
        "kind": "electricity",
        "unit": "kWh",
        "rate_cents_per_unit": "0.12",
    },
    "incentive-scheme": {"name": "Line bonus", "rate_cents_per_piece": "0.05", "dhu_limit": "2.0"},
    "operator-certification": {
        "skill": "sewing",
        "level": "advanced",
        "issued_date": "2026-01-01",
        "expiry_date": "2027-01-01",
    },
    "style": {"name": "Bare dress", "category": "dress", "smv_minutes": "20"},
    "audit-finding": {"severity": "major", "category": "quality", "due_date": "2026-04-15"},
    "line-operator": {"skill_grade": "A", "efficiency_bp": 9000},
    "defect-record": {"category": "stitching", "severity": "major", "defect_code": "open-seam"},
    "rework-order": {"defect_code": "open-seam"},
    "freight-quote": {
        "carrier": "Oceanic",
        "method": "sea",
        "origin": "Port A",
        "destination": "Port B",
    },
    "subcontract-order": {"sent_date": "2026-03-01", "due_date": "2026-03-15"},
    "maintenance-job": {"kind": "preventive"},
    "fit-comment": {"area": "sleeve", "severity": "critical"},

    "order-amendment": {"kind": "quantity"},
    "shipment-booking": {
        "carrier": "Oceanic",
        "method": "sea",
        "etd": "2026-03-30",
        "eta": "2026-04-25",
        "cutoff_date": "2026-03-28",
        "container_type": "40hq",
    },
    "debit-note": {"issued_date": "2026-04-16"},
}


class Cli:
    """Invoke stitchledger main() in-process against a scratch database."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    # Commands that take no --actor; everything else defaults to the
    # seeded admin so tests state only the actor when it is the subject.
    NO_ACTOR = frozenset({"init", "health", "metrics", "version", "calc"})

    def run(
        self, *args: str, json_output: bool = True, actor: str | None = "amina", **fields: object
    ) -> tuple[int, object, str]:
        # Compact call style: ok("buyer create", code="B-01", name="Northwind")
        if args and " " in args[0]:
            args = (*args[0].split(), *args[1:])
        expanded: list[str] = []
        for key, value in fields.items():
            flag = "--" + key.replace("_", "-")
            if value is True:
                expanded.append(flag)
            elif value is not False and value is not None:
                expanded.extend([flag, str(value)])
        args = (*args, *expanded)
        argv = ["--db", str(self.db_path)]
        if json_output:
            argv.append("--json")
        argv.extend(args)
        if actor and args and args[0] not in self.NO_ACTOR and "--actor" not in args:
            argv.extend(["--actor", actor])
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = main(argv)
        text = stdout.getvalue()
        run_payload: object = text
        if json_output and text.strip():
            run_payload = json.loads(text)
        elif json_output and stderr.getvalue().strip():
            # Errors render as JSON on stderr.
            try:
                run_payload = json.loads(stderr.getvalue())
            except json.JSONDecodeError:
                run_payload = stderr.getvalue()
        return code, run_payload, stderr.getvalue()

    def ok(self, *args: str, actor: str | None = "amina", **fields: object) -> dict:
        code, ok_payload, stderr = self.run(*args, actor=actor, **fields)
        assert code == 0, f"{args} -> {code}: {ok_payload} {stderr}"
        assert isinstance(ok_payload, dict)
        return ok_payload

    def _merged(self, entity_name: str, fields: dict[str, object]) -> dict[str, object]:
        declared = entity(entity_name).field_names
        merged = {name: value for name, value in SEEDED_FIELDS.items() if name in declared}
        merged.update(ENTITY_DEFAULTS.get(entity_name, {}))
        merged.update(fields)
        return merged

    def create(
        self,
        entity_name: str,
        code: str | None = None,
        *,
        actor: str | None = "amina",
        **fields: object,
    ) -> dict:
        """Create one record, filling seeded/setup defaults (see above).

        The record code may be named positionally, as most setup rows
        have one; explicit fields win over defaults. The merged row is
        exactly the row an equivalent ``ok("<entity> create", ...)``
        call would send for the fields it names.
        """
        if code is not None:
            assert "code" not in fields, "code named twice"
            fields["code"] = code
        return self.ok(f"{entity_name} create", actor=actor, **self._merged(entity_name, fields))

    # Named seed rows for the entities setup code creates most: the
    # entity name and its usual seed code live in the method, so a
    # setup row states only the fields that differ from the seeded
    # defaults; a second record names its code explicitly.
    # Actor-specific creates still go through create() directly.
    def line_operator(self, code: str | None = None, **fields: object) -> dict:
        return self.create("line-operator", code, **fields)

    def maintenance_job(self, code: str = "JOB-1", **fields: object) -> dict:
        return self.create("maintenance-job", code, **fields)

    def invoice(self, code: str = "INV-1", **fields: object) -> dict:
        return self.create("invoice", code, **fields)

    def defect_record(self, code: str | None = None, **fields: object) -> dict:
        return self.create("defect-record", code, **fields)

    def audit_finding(self, code: str = "FND-1", **fields: object) -> dict:
        return self.create("audit-finding", code, **fields)

    def fit_comment(self, code: str = "FC-1", **fields: object) -> dict:
        return self.create("fit-comment", code, **fields)

    def rework_order(self, code: str = "RW-1", **fields: object) -> dict:
        return self.create("rework-order", code, **fields)

    def freight_quote(self, code: str | None = None, **fields: object) -> dict:
        return self.create("freight-quote", code, **fields)

    def operator_certification(self, code: str | None = None, **fields: object) -> dict:
        return self.create("operator-certification", code, **fields)

    def purchase_order(self, code: str | None = None, **fields: object) -> dict:
        return self.create("purchase-order", code, **fields)

    def subcontract_order(self, code: str | None = None, **fields: object) -> dict:
        return self.create("subcontract-order", code, **fields)

    def finishing_entry(self, code: str | None = None, **fields: object) -> dict:
        return self.create("finishing-entry", code, **fields)

    def order_amendment(self, code: str = "AMD-1", **fields: object) -> dict:
        return self.create("order-amendment", code, **fields)

    def production_entry(self, code: str | None = None, **fields: object) -> dict:
        return self.create("production-entry", code, **fields)

    def fabric_roll(self, code: str | None = None, **fields: object) -> dict:
        return self.create("fabric-roll", code, **fields)

    def capa_action(self, code: str = "CAPA-1", **fields: object) -> dict:
        return self.create("capa-action", code, **fields)

    def cut_plan(self, code: str | None = None, **fields: object) -> dict:
        return self.create("cut-plan", code, **fields)

    def certificate(self, code: str = "CERT-1", **fields: object) -> dict:
        return self.create("certificate", code, **fields)

    def penalty_accrual(self, code: str | None = None, **fields: object) -> dict:
        return self.create("penalty-accrual", code, **fields)

    def carton(self, code: str = "CTN-1", **fields: object) -> dict:
        return self.create("carton", code, **fields)

    def utility_meter(self, code: str = "ELEC-1", **fields: object) -> dict:
        return self.create("utility-meter", code, **fields)

    def bundle(self, code: str = "BND-1", **fields: object) -> dict:
        return self.create("bundle", code, **fields)

    def inspection(self, code: str = "INS-1", **fields: object) -> dict:
        return self.create("inspection", code, **fields)

    def meter_reading(self, code: str = "RD-1", **fields: object) -> dict:
        return self.create("meter-reading", code, **fields)

    def wash_recipe(self, code: str = "WR-1", **fields: object) -> dict:
        return self.create("wash-recipe", code, **fields)

    def wash_batch(self, code: str = "WB-1", **fields: object) -> dict:
        return self.create("wash-batch", code, **fields)

    def machine(self, code: str = "M-1", **fields: object) -> dict:
        return self.create("machine", code, **fields)

    def label_batch(self, code: str = "LB-1", **fields: object) -> dict:
        return self.create("label-batch", code, **fields)

    def shipment(self, code: str = "SHP-1", **fields: object) -> dict:
        return self.create("shipment", code, **fields)

    def shipment_booking(self, code: str = "BK-1", **fields: object) -> dict:
        return self.create("shipment-booking", code, **fields)

    def reservation(self, code: str = "RSV-1", **fields: object) -> dict:
        return self.create("reservation", code, **fields)

    def cost_actual(self, code: str | None = None, **fields: object) -> dict:
        return self.create("cost-actual", code, **fields)

    def buyer(self, code: str | None = None, **fields: object) -> dict:
        return self.create("buyer", code, **fields)

    def barcode_assignment(self, code: str = "BC-1", **fields: object) -> dict:
        return self.create("barcode-assignment", code, **fields)

    def remnant(self, code: str = "REM-1", **fields: object) -> dict:
        return self.create("remnant", code, **fields)

    def incentive_scheme(self, code: str = "INC-STD", **fields: object) -> dict:
        return self.create("incentive-scheme", code, **fields)

    def debit_note(self, code: str = "DN-1", **fields: object) -> dict:
        return self.create("debit-note", code, **fields)

    def sample(self, code: str = "SMP-FIT", **fields: object) -> dict:
        return self.create("sample", code, **fields)

    def tna_task(self, code: str | None = None, **fields: object) -> dict:
        return self.create("tna-task", code, **fields)

    def style(self, code: str | None = None, **fields: object) -> dict:
        return self.create("style", code, **fields)

    def po_line(self, code: str | None = None, **fields: object) -> dict:
        return self.create("po-line", code, **fields)

    def lc_milestone(self, code: str | None = None, **fields: object) -> dict:
        return self.create("lc-milestone", code, **fields)

    def incentive_payout(self, code: str | None = None, **fields: object) -> dict:
        return self.create("incentive-payout", code, **fields)

    def sewing_line(self, code: str | None = None, **fields: object) -> dict:
        return self.create("sewing-line", code, **fields)

    def grade_rule(self, code: str | None = None, **fields: object) -> dict:
        return self.create("grade-rule", code, **fields)

    def fabric_test(self, code: str | None = None, **fields: object) -> dict:
        return self.create("fabric-test", code, **fields)

    def refused_create(
        self,
        entity_name: str,
        code: str | None = None,
        *,
        expect: int = 1,
        actor: str | None = "amina",
        error: str | None = None,
        **fields: object,
    ) -> dict:
        """Refused create with the same seeded/setup defaults as create().

        The merged row is identical to the equivalent refused() call
        naming every field, so the refusal under test is unchanged;
        a test whose subject is a defaulted field passes it explicitly.
        """
        if code is not None:
            assert "code" not in fields, "code named twice"
            fields["code"] = code
        merged = self._merged(entity_name, fields)
        return self.refused(
            f"{entity_name} create", expect=expect, actor=actor, error=error, **merged
        )

    def negative(self, *args: str, actor: str | None = "amina", **fields: object) -> dict:
        """Run a command whose answer is negative: exit 1 with a payload.

        Distinct from refused(): the command answered, and the answer
        (a verdict, a shortage, a gap list) is the subject of the test.
        """
        code, negative_payload, stderr = self.run(*args, actor=actor, **fields)
        assert code == 1, f"{args} -> {code}: {negative_payload} {stderr}"
        assert isinstance(negative_payload, dict)
        return negative_payload

    def unusable(self, *args: str, actor: str | None = "amina", **fields: object) -> object:
        """Run a command that must fail as unusable: exit 2.

        The payload is returned unasserted: typed errors render as a
        dict, argparse usage errors as text, and tests state which.
        """
        code, unusable_payload, stderr = self.run(*args, actor=actor, **fields)
        assert code == 2, f"{args} -> {code}: {unusable_payload} {stderr}"
        return unusable_payload

    def refused(
        self,
        *args: str,
        expect: int = 1,
        actor: str | None = "amina",
        error: str | None = None,
        **fields: object,
    ) -> dict:
        """Refused command: exit code asserted, error code too when named."""
        got, refused_payload, _ = self.run(*args, actor=actor, **fields)
        assert got == expect, f"{args} -> {got}: {refused_payload}"
        assert isinstance(refused_payload, dict)
        if error is not None:
            assert refused_payload["error"] == error, f"{args} -> {refused_payload}"
        return refused_payload

    def text(
        self, *args: str, actor: str | None = "amina", **fields: object
    ) -> tuple[int, str, str]:
        code, text_payload, stderr = self.run(*args, json_output=False, actor=actor, **fields)
        return code, str(text_payload), stderr


@pytest.fixture()
def cli(tmp_path: Path) -> Cli:
    runner = Cli(tmp_path / "factory.db")
    runner.ok("init", actor_name="amina", name="Amina", factory_name="Test Factory")
    return runner


@pytest.fixture()
def factory(cli: Cli) -> Cli:
    """A seeded factory: buyer, style, PO with matrix, fabric, line."""
    cli.ok(
        "buyer create",
        code="B-01",
        name="Northwind",
        country="DE",
        contact_email="orders@example.com",
    )
    cli.ok(
        "style create",
        code="ST-100",
        name="Crew tee",
        category="knit_top",
        smv_minutes="12.5",
        target_cost_cents="4.50",
    )
    cli.ok(
        "purchase-order create",
        code="PO-1",
        buyer_id="B-01",
        style_id="ST-100",
        quantity="1000",
        unit_price_cents="6.25",
        order_date="2026-01-05",
        ship_date="2026-04-01",
        penalty_bp_per_week="100",
    )
    for colour, size, qty in (("navy", "S", 250), ("navy", "M", 500), ("navy", "L", 250)):
        cli.ok("po-line create", po_id="PO-1", colour=colour, size=size, quantity=str(qty))
    cli.ok(
        "bom-line create",
        style_id="ST-100",
        item_kind="fabric",
        item_code="FAB-1",
        consumption="1.20",
        unit="metre",
        wastage_bp="300",
        unit_cost_cents="2.00",
    )
    cli.ok(
        "bom-line create",
        style_id="ST-100",
        item_kind="trim",
        item_code="LBL-1",
        consumption="1",
        unit="piece",
        unit_cost_cents="0.10",
    )
    cli.ok(
        "operation create",
        style_id="ST-100",
        seq="1",
        name="Join shoulders",
        machine="overlock",
        smv_minutes="2.5",
    )
    cli.ok(
        "operation create",
        style_id="ST-100",
        seq="2",
        name="Hem",
        machine="flatlock",
        smv_minutes="10",
    )
    cli.ok(
        "fabric-roll create",
        code="R-1",
        fabric_code="FAB-1",
        colour="navy",
        shade_lot="S1",
        width_cm="180",
        gsm="180",
        length_m="1500",
        received_date="2026-01-10",
    )
    cli.ok("sewing-line create", code="L-1", name="Line 1", operators="25", shift_minutes="480")
    return cli


def inspect_roll_ok(cli: Cli, code: str = "R-1", metres: str = "1500") -> dict:
    return cli.ok(
        "fabric-roll inspect",
        key=code,
        inspected_m=metres,
        points="30",
        length_yards="1640",
        width_inches="71",
    )


# Shared seed helpers: one home for the arrange steps several areas need,
# instead of a copy per test module.
def reserve(cli: Cli, code: str, metres: str) -> dict:
    return cli.ok("reservation create", code=code, po_id="PO-1", roll_id="R-1", metres=metres)


def open_final(cli: Cli, code: str, lot: int = 1000, aql: str = "2.5") -> dict:
    return cli.ok(
        "inspection create", code=code, po_id="PO-1", kind="final", lot_size=str(lot), aql=aql
    )


def close(cli: Cli, code: str, defects: int, date: str = "2026-03-20") -> dict:
    return cli.ok(
        "inspection result",
        key=code,
        defects_found=str(defects),
        inspector="Nadia",
        inspected_date=date,
    )


def accept_final(cli: Cli, code: str = "INS-F") -> None:
    open_final(cli, code)
    close(cli, code, 3, date="2026-03-28")


def make_invoice(cli: Cli, code: str = "INV-1", amount: str = "6250.00") -> dict:
    return cli.ok(
        "invoice create",
        code=code,
        buyer_id="B-01",
        po_id="PO-1",
        amount_cents=amount,
        issued_date="2026-04-05",
        due_date="2026-05-20",
    )


def pack(cli: Cli, quantity: int = 1000) -> None:
    cli.ok(
        "carton create",
        code="CTN-1",
        po_id="PO-1",
        colour="navy",
        size_mix="S:M:L 1:2:1",
        quantity=quantity,
        gross_weight_kg="420",
    )


def ship(cli: Cli, code: str = "SHP-1", quantity: int = 1000) -> dict:
    return cli.ok(
        "shipment create",
        code=code,
        po_id="PO-1",
        ship_date="2026-04-01",
        method="sea",
        quantity=quantity,
        tracking_ref="MSKU-123",
    )


def make_bundle(cli: Cli, code: str = "BND-1", quantity: int = 50) -> dict:
    cut_plan(cli)
    return cli.ok(
        "bundle create", code=code, cut_plan_id="CP-1", colour="navy", size="M", quantity=quantity
    )


def produce(
    cli: Cli, produced: int, entry_date: str = "2026-03-20", hour: int = 9, defects: int = 0
) -> None:
    cli.ok(
        "production-entry create",
        line_id="L-1",
        po_id="PO-1",
        entry_date=entry_date,
        hour=hour,
        produced=produced,
        defects=defects,
        operators_present=25,
    )


def finish(cli: Cli, code: str, process: str, quantity: int, defects: int = 0) -> dict:
    entry = cli.ok(
        "finishing-entry create",
        code=code,
        po_id="PO-1",
        process=process,
        quantity=quantity,
        defects=defects,
        entry_date="2026-03-25",
    )
    cli.ok("finishing-entry transition", key=code, to="done")
    return entry


def trim_stock(cli: Cli, quantity: int, code: str = "TRM-1") -> None:
    cli.ok(
        "trim-stock create",
        code=code,
        item_code="LBL-1",
        description="Care labels",
        quantity=quantity,
        unit="piece",
        unit_cost_cents="0.10",
    )


def second_order(
    cli: Cli,
    code: str = "PO-2",
    quantity: int = 500,
    ship_date: str = "2026-04-15",
    order_date: str = "2026-02-15",
) -> None:
    cli.ok(
        "purchase-order create",
        code=code,
        buyer_id="B-01",
        style_id="ST-100",
        quantity=quantity,
        unit_price_cents="6.25",
        order_date=order_date,
        ship_date=ship_date,
    )


def certificate(cli: Cli, code: str, kind: str, expiry: str, issued: str = "2025-01-01") -> None:
    cli.ok(
        "certificate create",
        code=code,
        kind=kind,
        issuer="Example Audits",
        issued_date=issued,
        expiry_date=expiry,
    )


def operator(cli: Cli, line: str, code: str, grade: str, efficiency: int) -> None:
    cli.ok(
        "line-operator create",
        line_id=line,
        operator_code=code,
        name=f"Operator {code}",
        skill_grade=grade,
        efficiency_bp=efficiency,
    )


def mark_absent(cli: Cli, operator_code: str) -> None:
    roster = cli.ok("line-operator list", limit=50)
    mark_absent_row = next(r for r in roster["rows"] if r["operator_code"] == operator_code)
    cli.ok("line-operator transition", key=str(mark_absent_row["id"]), to="absent")


def small_line(cli: Cli, code: str, operators: int) -> None:
    cli.ok(
        "sewing-line create", code=code, name=f"Line {code}", operators=operators, shift_minutes=480
    )


def rework(cli: Cli, code: str, quantity: int, opened: str) -> None:
    cli.ok(
        "rework-order create",
        code=code,
        bundle_id="BND-1",
        defect_code="OPEN-SEAM",
        quantity=quantity,
        opened_date=opened,
    )


def defect(cli: Cli, code: str, category: str, severity: str, count: int) -> None:
    cli.ok(
        "defect-record create",
        inspection_id="INS-1",
        defect_code=code,
        category=category,
        count=count,
        severity=severity,
    )


def bundle(cli: Cli, code: str, quantity: int, moves: int = 0) -> None:
    cli.ok(
        "bundle create", code=code, cut_plan_id="CP-1", colour="navy", size="M", quantity=quantity
    )
    for stage in ("sewing", "finishing", "packing")[:moves]:
        cli.ok("bundle move", key=code, to_stage=stage)


def fabric_roll(
    cli: Cli,
    code: str,
    supplier: str = "",
    fabric_code: str = "FAB-1",
    length_m: str = "1500",
    colour: str = "navy",
    shade_lot: str = "S1",
    received_date: str = "2026-01-10",
) -> None:
    cli.ok(
        "fabric-roll create",
        code=code,
        fabric_code=fabric_code,
        colour=colour,
        shade_lot=shade_lot,
        width_cm="180",
        gsm="180",
        length_m=length_m,
        supplier=supplier,
        received_date=received_date,
    )


def unpriced_roll(cli: Cli) -> None:
    """A roll of an unpriced fabric from a second supplier (R-X1)."""
    fabric_roll(
        cli,
        "R-X1",
        supplier="Beta Mills",
        fabric_code="FAB-X",
        length_m="100",
        colour="black",
        shade_lot="S9",
        received_date="2026-01-12",
    )


def washco_order(cli: Cli) -> None:
    """The standard WashCo washing subcontract order SUB-1."""
    cli.subcontract_order(
        code="SUB-1",
        vendor="WashCo",
        process="washing",
        quantity=1000,
        rate_cents_per_piece="0.40",
    )


def maersk_quote(cli: Cli) -> None:
    """The standard Maersk Alexandria-Hamburg freight quote FQ-1."""
    cli.freight_quote(
        code="FQ-1",
        carrier="Maersk",
        origin="Alexandria",
        destination="Hamburg",
        rate_cents_per_cbm="18.00",
        transit_days=18,
        valid_until="2026-04-30",
    )


def complete_wash(
    cli: Cli, code: str, shrinkage: int, date: str = "2026-03-10"
) -> tuple[int, dict]:
    """Run a wash batch and complete it through the raw CLI flags."""
    cli.ok("wash-batch transition", key=code, to="running")
    code_exit, payload, _ = cli.run(
        "wash-batch",
        "complete",
        "--key",
        code,
        "--shrinkage-bp",
        str(shrinkage),
        "--completed-date",
        date,
    )
    return code_exit, payload


# The port-storage tariff case two suites price exactly.
PORT_STORAGE_CASE: dict[str, str] = {
    "containers": "6",
    "days": "18",
    "free_days": "7",
    "tier1_days": "7",
    "tier1_rate_cents_per_day": "4500",
    "tier2_rate_cents_per_day": "9000",
}


def certify_operator(
    cli: Cli, code: str, operator: str, skill: str, level: str, issued: str, expiry: str
) -> dict:
    """Issue one operator certification with stated window and level."""
    return cli.operator_certification(
        code,
        operator_code=operator,
        skill=skill,
        level=level,
        issued_date=issued,
        expiry_date=expiry,
    )


def report(cli: Cli, name: str, as_of: str = "2026-03-20") -> dict:
    return cli.ok("report run", name=name, as_of=as_of)


def only_row(payload: dict, **expected: object) -> dict:
    """The single row of a board/report payload, with stated fields.

    Boards answering one row are asserted field by field; the row
    unpack and equality asserts state once here, call sites name
    the payload and the fields that matter.
    """
    (row,) = payload["rows"]
    for field, value in expected.items():
        assert row[field] == value, field
    return row


def assert_reports(
    cli: Cli, names: list[str], *, total: int | None = None, run: bool = True
) -> None:
    """A batch of reports is listed and each runs.

    Every report answers its own name with a total matching its rows.
    The registry total itself is pinned once, in the docs/hygiene
    suite; batch tests state only their report names.
    """
    listing = cli.ok("report list")
    if total is not None:
        assert listing["total"] == total
    assert set(names) <= {row["name"] for row in listing["rows"]}
    if run:
        for name in names:
            assert_reports_result = report(cli, name)
            assert assert_reports_result["report"] == name
            assert assert_reports_result["total"] == len(assert_reports_result["rows"])


def cut_plan(
    cli: Cli,
    code: str = "CP-1",
    *,
    marker_length_m: str = "6.5",
    plies: int = 80,
    efficiency_bp: int = 8200,
    planned_qty: int = 1000,
) -> dict:
    """Seed one cut plan on PO-1; defaults are the shared factory lay."""
    return cli.ok(
        "cut-plan create",
        code=code,
        po_id="PO-1",
        marker_length_m=marker_length_m,
        plies=plies,
        efficiency_bp=efficiency_bp,
        planned_qty=planned_qty,
    )


def lc_milestone(
    cli: Cli, code: str = "LC-1", *, pct_bp: int = 3000, due_date: str = "2026-03-01"
) -> dict:
    """Seed one sight LC milestone on PO-1."""
    return cli.ok(
        "lc-milestone create",
        code=code,
        po_id="PO-1",
        name="sight",
        pct_bp=pct_bp,
        due_date=due_date,
    )


@pytest.fixture()
def final_accepted(factory: Cli) -> Cli:
    """Seeded factory with the final inspection accepted."""
    accept_final(factory)
    return factory


@pytest.fixture()
def roll_inspected(factory: Cli) -> Cli:
    """Seeded factory with roll R-1 inspected and accepted."""
    inspect_roll_ok(factory)
    return factory


@pytest.fixture()
def invoice_made(factory: Cli) -> Cli:
    """Seeded factory with invoice INV-1 issued against PO-1."""
    make_invoice(factory)
    return factory


@pytest.fixture()
def packed(factory: Cli) -> Cli:
    """Seeded factory with carton CTN-1 packed for PO-1."""
    pack(factory)
    return factory
