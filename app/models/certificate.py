from pydantic import BaseModel, ConfigDict, Field

from app.models.base import INCLUDE_DELETED_DESCRIPTION, BaseReadFields
from app.models.external_id import OinFallbackExternalId

ORGANIZATION_IDENTIFIER_DESCRIPTION = (
    "The organization identifier of the client certificate: oin:<OIN>, ura:<URA> or kvk:<KVK>. "
    "A value without a type prefix is treated as an OIN"
)


class CertificateFields(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    organization_identifier: OinFallbackExternalId = Field(description=ORGANIZATION_IDENTIFIER_DESCRIPTION)
    domain: str


class CertificateQueryParams(BaseModel):
    include_deleted: bool = Field(default=False, description=INCLUDE_DELETED_DESCRIPTION)


class Certificate(CertificateFields, BaseReadFields):
    pass
