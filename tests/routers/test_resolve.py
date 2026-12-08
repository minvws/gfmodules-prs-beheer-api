import uuid
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.models.client import ResolveRequest, ResolveResponse
from app.models.external_id import ExternalId
from tests.conftest import TEST_ORG_NAME, VALID_OIN

RESOLVE = "/clients/resolve"
ORG_OIN = "00000099000000009000"


def _body(**overrides: object) -> dict[str, object]:
    body: dict[str, object] = {
        "client_id": str(uuid.uuid4()),
        "certificate_organization_identifier": VALID_OIN.value,
        "certificate_domains": ["Client"],
        "organization_external_id": ORG_OIN,
    }
    body.update(overrides)
    return body


@pytest.mark.parametrize("scopes", ["read write", "read", ""])
def test_resolve_returns_scopes_and_organization_name(
    api: TestClient, mock_client_service: MagicMock, scopes: str
) -> None:
    resolve_response = ResolveResponse(scopes=scopes, organization_name=TEST_ORG_NAME, matched_domain="Client")
    mock_client_service.resolve.return_value = resolve_response
    client_id = uuid.uuid4()

    response = api.post(RESOLVE, json=_body(client_id=str(client_id)))

    assert response.status_code == 200
    assert response.json() == {
        "scopes": scopes,
        "organization_name": "Test Organization",
        "matched_domain": "Client",
    }
    mock_client_service.resolve.assert_called_once_with(
        ResolveRequest(
            client_id=client_id,
            organization_external_id=ExternalId(f"oin:{ORG_OIN}"),
            certificate_domains=["Client"],
            certificate_organization_identifier=VALID_OIN,
        )
    )


@pytest.mark.parametrize(
    "body",
    [
        {  # missing client_id
            "certificate_organization_identifier": str(VALID_OIN),
            "certificate_domains": ["C"],
            "organization_external_id": ORG_OIN,
        },
        {  # missing certificate_organization_identifier
            "client_id": str(uuid.uuid4()),
            "certificate_domains": ["C"],
            "organization_external_id": ORG_OIN,
        },
        {  # missing certificate_domains
            "client_id": str(uuid.uuid4()),
            "certificate_organization_identifier": str(VALID_OIN),
            "organization_external_id": ORG_OIN,
        },
        {  # missing organization_external_id
            "client_id": str(uuid.uuid4()),
            "certificate_organization_identifier": str(VALID_OIN),
            "certificate_domains": ["C"],
        },
        {  # malformed organization_external_id
            "client_id": str(uuid.uuid4()),
            "certificate_organization_identifier": str(VALID_OIN),
            "certificate_domains": ["C"],
            "organization_external_id": "invalid-oin",
        },
        {  # malformed client_id
            "client_id": "not-a-uuid",
            "certificate_organization_identifier": str(VALID_OIN),
            "certificate_domains": ["C"],
            "organization_external_id": ORG_OIN,
        },
    ],
)
def test_resolve_invalid_body_returns_422(
    api: TestClient, mock_client_service: MagicMock, body: dict[str, object]
) -> None:
    response = api.post(RESOLVE, json=body)
    assert response.status_code == 422
    mock_client_service.resolve.assert_not_called()


@pytest.mark.parametrize(
    "organization_external_id, certificate_organization_identifier, expected_organization, expected_certificate",
    [
        (f"oin:{ORG_OIN}", VALID_OIN.value, f"oin:{ORG_OIN}", VALID_OIN.value),
        (ORG_OIN, VALID_OIN.identifier, f"oin:{ORG_OIN}", VALID_OIN.value),
        ("ura:12345678", "kvk:12345678", "ura:12345678", "kvk:12345678"),
        ("kvk:12345678", "ura:123", "kvk:12345678", "ura:00000123"),
    ],
    ids=["typed-oin", "bare-is-oin", "ura-and-kvk", "kvk-and-padded-ura"],
)
def test_resolve_accepts_external_ids(
    api: TestClient,
    mock_client_service: MagicMock,
    organization_external_id: str,
    certificate_organization_identifier: str,
    expected_organization: str,
    expected_certificate: str,
) -> None:
    mock_client_service.resolve.return_value = ResolveResponse(
        scopes="read", organization_name=TEST_ORG_NAME, matched_domain="Client"
    )
    client_id = uuid.uuid4()

    response = api.post(
        RESOLVE,
        json=_body(
            client_id=str(client_id),
            organization_external_id=organization_external_id,
            certificate_organization_identifier=certificate_organization_identifier,
        ),
    )

    assert response.status_code == 200
    mock_client_service.resolve.assert_called_once_with(
        ResolveRequest(
            client_id=client_id,
            organization_external_id=ExternalId(expected_organization),
            certificate_domains=["Client"],
            certificate_organization_identifier=ExternalId(expected_certificate),
        )
    )


@pytest.mark.parametrize("field", ["organization_external_id", "certificate_organization_identifier"])
@pytest.mark.parametrize("value", ["abc:12345678", "oin:123", "kvk:1234", "ura:123456789", "12345678"])
def test_resolve_rejects_invalid_external_ids(
    api: TestClient, mock_client_service: MagicMock, field: str, value: str
) -> None:
    response = api.post(RESOLVE, json=_body(**{field: value}))

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", field]
    mock_client_service.resolve.assert_not_called()
