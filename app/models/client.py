from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.enums.authorization_scope import AuthorizationScope
from app.enums.personal_id_type import PersonalIdType
from app.models.base import INCLUDE_DELETED_DESCRIPTION, BaseReadFields
from app.models.external_id import OinFallbackExternalId

DOMAIN_DESCRIPTION = "The domains from the client certificate's CN and SAN entries"
ORGANIZATION_IDENTIFIER_DESCRIPTION = (
    "The organization identifier of the client certificate (oin:, ura: or kvk:). A bare value is an OIN"
)
EXTERNAL_ID_DESCRIPTION = (
    "The external id of the organization the client acts on behalf of (oin:, ura: or kvk:). A bare value is an OIN"
)
CLIENT_ID_DESCRIPTION = "The assigned id of the Cient."
ORGANIZATION_NAME_DESCRIPTION = "The name of the organization the client acts on behalf of"
CLIENT_NAME_DESCRIPTION = "The human-readable name of the client"
CLIENT_NAME_MAX_LENGTH = 255
MATCHED_DOMAIN_DESCRIPTION = "The registered domain that matched one of the presented certificate_domains"


class ClientFields(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=CLIENT_NAME_MAX_LENGTH)] = (
        Field(description=CLIENT_NAME_DESCRIPTION, examples=["ClientName"])
    )
    scopes: list[AuthorizationScope] = Field(examples=[[AuthorizationScope.ADMINISTRATION]])
    request_personal_id_types: list[PersonalIdType] = Field(examples=[[PersonalIdType.OPRF]])
    certificates: list[UUID] = []


class ClientCreate(ClientFields):
    pass


class ClientUpdate(ClientFields):
    deleted: bool = Field(examples=[False])


class ClientQueryParams(BaseModel):
    include_deleted: bool = Field(default=False, description=INCLUDE_DELETED_DESCRIPTION)


class Client(BaseReadFields, ClientFields):
    organization_id: UUID


class ResolveRequest(BaseModel):
    client_id: UUID = Field(description=CLIENT_ID_DESCRIPTION)
    organization_external_id: OinFallbackExternalId = Field(description=EXTERNAL_ID_DESCRIPTION)
    certificate_domains: list[str] = Field(description=DOMAIN_DESCRIPTION)
    certificate_organization_identifier: OinFallbackExternalId = Field(description=ORGANIZATION_IDENTIFIER_DESCRIPTION)


class ResolveResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    scopes: str = Field()
    organization_name: str | None = Field(default=None, description=ORGANIZATION_NAME_DESCRIPTION)
    matched_domain: str = Field(description=MATCHED_DOMAIN_DESCRIPTION)
