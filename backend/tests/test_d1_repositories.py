from decimal import Decimal
from uuid import uuid4

import pytest

from app.repositories.d1 import D1Database, D1FinanceRepository
from app.repositories.d1.finance import (
    PaymentAllocation,
    paise_to_rupees,
    rupees_to_paise,
)


class FakeStatement:
    def __init__(self, query: str) -> None:
        self.query = query
        self.parameters: tuple[object, ...] = ()

    def bind(self, *values: object) -> "FakeStatement":
        self.parameters = values
        return self

    async def first(self):
        return None

    async def all(self):
        return {"results": []}

    async def run(self):
        return {"success": True}


class FakeD1Binding:
    def __init__(self) -> None:
        self.batches: list[list[FakeStatement]] = []
        self.statements: list[FakeStatement] = []

    def prepare(self, query: str) -> FakeStatement:
        statement = FakeStatement(query)
        self.statements.append(statement)
        return statement

    async def batch(self, statements: list[FakeStatement]):
        self.batches.append(statements)
        return [{"success": True} for _ in statements]


def test_money_conversion_is_exact_and_rejects_float_values() -> None:
    assert rupees_to_paise(Decimal("125.07")) == 12507
    assert paise_to_rupees(12507) == Decimal("125.07")
    with pytest.raises(ValueError, match="smaller than one paise"):
        rupees_to_paise(Decimal("1.001"))
    with pytest.raises(TypeError, match="Decimal"):
        rupees_to_paise(1.25)  # type: ignore[arg-type]


@pytest.mark.anyio
async def test_payment_writes_use_bound_values_and_one_atomic_d1_batch() -> None:
    binding = FakeD1Binding()
    repository = D1FinanceRepository(D1Database(binding))
    payment_id = uuid4()
    enrolment_id = uuid4()
    student_id = uuid4()
    installment_id = uuid4()
    injection_text = "cash'); DELETE FROM payments; --"

    result = await repository.record_payment(
        payment_id=payment_id,
        payment_number="PAY-CRAC-2027-000001",
        enrolment_id=enrolment_id,
        student_id=student_id,
        amount=Decimal("10.50"),
        currency="INR",
        payment_method="cash",
        reference_number=None,
        provider="manual",
        paid_at="2027-01-01T00:00:00Z",
        idempotency_key=None,
        request_fingerprint=None,
        notes=injection_text,
        recorded_by_id=None,
        created_at="2027-01-01T00:00:00Z",
        allocations=[
            PaymentAllocation(installment_id, Decimal("10.50")),
        ],
    )

    assert len(binding.batches) == 1
    assert len(binding.batches[0]) == 4
    payment_insert = binding.batches[0][0]
    assert (
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'posted', ?, ?, ?, ?, ?)"
        in payment_insert.query
    )
    assert payment_insert.parameters[0] == payment_id.hex
    assert payment_insert.parameters[4] == 1050
    assert injection_text in payment_insert.parameters
    assert injection_text not in payment_insert.query
    assert result[0]["success"] is True


@pytest.mark.anyio
async def test_mismatched_allocation_does_not_send_partial_payment_batch() -> None:
    binding = FakeD1Binding()
    repository = D1FinanceRepository(D1Database(binding))

    with pytest.raises(ValueError, match="allocation total"):
        await repository.record_payment(
            payment_id=uuid4(),
            payment_number="PAY-CRAC-2027-000002",
            enrolment_id=uuid4(),
            student_id=uuid4(),
            amount=Decimal("10.00"),
            currency="INR",
            payment_method="cash",
            reference_number=None,
            provider="manual",
            paid_at="2027-01-01T00:00:00Z",
            idempotency_key=None,
            request_fingerprint=None,
            notes=None,
            recorded_by_id=None,
            created_at="2027-01-01T00:00:00Z",
            allocations=[
                PaymentAllocation(uuid4(), Decimal("9.00")),
            ],
        )

    assert binding.batches == []
