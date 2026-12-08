from typing import Any

import pytest
from pydantic import BaseModel, ValidationError
from sqlalchemy.dialects import postgresql

from app.db.types.external_id_type import ExternalIdType
from app.models.certificate import CertificateFields
from app.models.external_id import ExternalId, IdentifierType, OinFallbackExternalId
from app.models.oin import Oin
from app.models.organization import OrganizationQueryParams

OIN = "00000099000000001000"


@pytest.mark.parametrize(
    "value, identifier_type, identifier",
    [
        (f"oin:{OIN}", IdentifierType.OIN, OIN),
        ("ura:12345678", IdentifierType.URA, "12345678"),
        ("ura:123", IdentifierType.URA, "00000123"),
        ("kvk:12345678", IdentifierType.KVK, "12345678"),
    ],
)
def test_should_parse_each_type(value: str, identifier_type: IdentifierType, identifier: str) -> None:
    external_id = ExternalId(value)

    assert external_id.type == identifier_type
    assert external_id.identifier == identifier
    assert str(external_id) == f"{identifier_type}:{identifier}"


@pytest.mark.parametrize(
    "value, message",
    [
        (OIN, "Expected <type>:<identifier>"),
        ("abc:12345678", "Unknown external id type 'abc'"),
        ("OIN:" + OIN, "Unknown external id type 'OIN'"),
        ("oin:12345678", "Invalid OIN"),
        ("ura:", "Invalid URA number"),
        ("ura:123456789", "Invalid URA number"),
        ("kvk:1234567", "Invalid KVK number"),
        ("kvk:1234567a", "Invalid KVK number"),
    ],
)
def test_should_reject_invalid_values(value: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        ExternalId(value)


@pytest.mark.parametrize("value", [None, 12345678])
def test_should_reject_non_strings(value: Any) -> None:
    with pytest.raises(TypeError):
        ExternalId(value)


@pytest.mark.parametrize(
    "value, expected",
    [(OIN, f"oin:{OIN}"), (Oin(OIN), f"oin:{OIN}"), (f"oin:{OIN}", f"oin:{OIN}"), ("kvk:12345678", "kvk:12345678")],
)
def test_with_oin_fallback_should_only_type_bare_values(value: Any, expected: str) -> None:
    assert ExternalId.with_oin_fallback(value).value == expected


def test_should_compare_on_normalized_value() -> None:
    assert ExternalId("ura:123") == ExternalId("ura:00000123")
    assert ExternalId("ura:12345678") != ExternalId("kvk:12345678")
    assert ExternalId(f"oin:{OIN}") != f"oin:{OIN}"
    assert len({ExternalId("ura:123"), ExternalId("ura:00000123")}) == 1


class _Model(BaseModel):
    external_id: OinFallbackExternalId


@pytest.mark.parametrize(
    "value, expected",
    [(OIN, f"oin:{OIN}"), (f"oin:{OIN}", f"oin:{OIN}"), ("ura:123", "ura:00000123"), ("kvk:12345678", "kvk:12345678")],
)
def test_oin_fallback_field_should_type_bare_values_and_serialize_as_string(value: str, expected: str) -> None:
    model = _Model.model_validate({"external_id": value})

    assert model.external_id == ExternalId(expected)
    assert model.model_dump(mode="json") == {"external_id": expected}


@pytest.mark.parametrize("value", ["12345678", "abc:12345678", "kvk:1", "", None])
def test_oin_fallback_field_should_reject_invalid_values(value: Any) -> None:
    with pytest.raises(ValidationError):
        _Model.model_validate({"external_id": value})


def test_certificate_and_query_fields_use_the_oin_fallback() -> None:
    assert CertificateFields(organization_identifier=OIN, domain="d").organization_identifier == ExternalId(  # type: ignore[arg-type]
        f"oin:{OIN}"
    )
    assert OrganizationQueryParams(external_id="ura:12345678").external_id == ExternalId("ura:12345678")  # type: ignore[arg-type]


def test_column_type_should_store_typed_values() -> None:
    dialect = postgresql.dialect()  # type: ignore[no-untyped-call]

    assert ExternalIdType().process_bind_param(ExternalId("kvk:12345678"), dialect) == "kvk:12345678"
    assert ExternalIdType().process_bind_param(OIN, dialect) == f"oin:{OIN}"
    assert ExternalIdType().process_bind_param(None, dialect) is None
    assert ExternalIdType().process_result_value("ura:12345678", dialect) == ExternalId("ura:12345678")
    assert ExternalIdType().process_result_value(None, dialect) is None


def test_column_type_should_reject_untyped_database_values() -> None:
    with pytest.raises(ValueError):
        ExternalIdType().process_result_value(OIN, postgresql.dialect())  # type: ignore[no-untyped-call]
