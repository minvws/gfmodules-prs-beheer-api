import uuid
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.models.client import ResolveRequest, ResolveResponse
from app.models.oin import Oin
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
            organization_external_id=Oin(ORG_OIN),
            certificate_domains=["Client"],
            certificate_organization_identifier=VALID_OIN.value,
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
    "organization_external_id, certificate_organization_identifier",
    [
        (f"oin:{ORG_OIN}", f"oin:{VALID_OIN.value}"),
        (ORG_OIN, f"oin:{VALID_OIN.value}"),
        (f"oin:{ORG_OIN}", VALID_OIN.value),
    ],
    ids=["both-typed", "typed-certificate", "typed-organization"],
)
def test_resolve_accepts_oin_external_ids(
    api: TestClient,
    mock_client_service: MagicMock,
    organization_external_id: str,
    certificate_organization_identifier: str,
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
            organization_external_id=Oin(ORG_OIN),
            certificate_domains=["Client"],
            certificate_organization_identifier=VALID_OIN.value,
        )
    )


@pytest.mark.parametrize("organization_external_id", ["ura:12345678", "kvk:12345678", "abc:123", "oin:123"])
def test_resolve_rejects_other_organization_external_id_types(
    api: TestClient, mock_client_service: MagicMock, organization_external_id: str
) -> None:
    response = api.post(RESOLVE, json=_body(organization_external_id=organization_external_id))

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "organization_external_id"]
    mock_client_service.resolve.assert_not_called()


def test_resolve_passes_other_certificate_identifier_types_on() -> None:
    request = ResolveRequest.model_validate(_body(certificate_organization_identifier="kvk:12345678"))

    assert request.certificate_organization_identifier == "kvk:12345678"
