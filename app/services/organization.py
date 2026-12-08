import logging
from datetime import UTC, datetime
from uuid import UUID

from app.db.db import Database
from app.db.models.hsm_key_versions import HsmKeyVersionEntity
from app.db.models.organization import OrganizationEntity
from app.db.repository.organization import OrganizationRepository
from app.db.repository.personal_id_type import PersonalIdTypeRepository
from app.db.repository.scope import ScopeRepository
from app.exceptions import (
    OrganizationHasActiveClientsError,
    OrganizationNotFoundError,
    PersonalIdTypesNotFoundError,
    ScopesNotFoundError,
)
from app.logging import audit
from app.logging.context import set_organization_log_context
from app.models.external_id import ExternalId
from app.models.organization import Organization, OrganizationCreate, OrganizationUpdate
from app.utils.datetime import now_utc

logger = logging.getLogger(__name__)


class OrganizationService:
    def __init__(self, db: Database) -> None:
        self.db = db

    def create_one(self, input: OrganizationCreate) -> Organization:
        with self.db.get_db_session(commit=True) as session:
            repo = session.get_repository(OrganizationRepository)
            personal_id_type_repo = session.get_repository(PersonalIdTypeRepository)
            scope_repo = session.get_repository(ScopeRepository)
            receive_personal_id_types = personal_id_type_repo.get_many(
                [str(e) for e in input.receive_personal_id_types]
            )
            scopes = scope_repo.get_many(input.scopes)
            if len(scopes) != len(input.scopes):
                raise ScopesNotFoundError()
            if len(receive_personal_id_types) != len(input.receive_personal_id_types):
                raise PersonalIdTypesNotFoundError("Not all of provided receive personal_id_types exists")
            request_personal_id_types = personal_id_type_repo.get_many(
                [str(e) for e in input.request_personal_id_types]
            )
            if len(request_personal_id_types) != len(input.request_personal_id_types):
                raise PersonalIdTypesNotFoundError("Not all of provided request personal_id_types exists")
            entity: OrganizationEntity = repo.add_one(
                OrganizationEntity(
                    external_id=input.external_id,
                    name=input.name,
                    scopes=scopes,
                    receive_personal_id_types=receive_personal_id_types,
                    request_personal_id_types=request_personal_id_types,
                    hsm_key_versions=[
                        HsmKeyVersionEntity(
                            version=0,
                            from_dt=now_utc(),
                        ),
                    ],
                )
            )
            session.flush()
            set_organization_log_context(entity.external_id, entity.name)
            organization = Organization(**entity.to_dict())
        audit.organization_registered(organization)
        return organization

    def get_one(self, id: UUID) -> Organization:
        with self.db.get_db_session() as session:
            repo = session.get_repository(OrganizationRepository)
            entity = repo.get_one(id)
            if not entity:
                raise OrganizationNotFoundError()
            set_organization_log_context(entity.external_id, entity.name)
            return Organization(**entity.to_dict())

    def get_many(
        self,
        external_id: ExternalId | None = None,
        name: str | None = None,
        include_deleted: bool = False,
    ) -> list[Organization]:
        with self.db.get_db_session() as session:
            repo = session.get_repository(OrganizationRepository)
            entities = repo.get_many(external_id=external_id, name=name, include_deleted=include_deleted)

            return [Organization(**entity.to_dict()) for entity in entities]

    def update_one(self, id: UUID, organization_update: OrganizationUpdate) -> Organization:
        with self.db.get_db_session(commit=True) as session:
            repo = session.get_repository(OrganizationRepository)
            scope_repo = session.get_repository(ScopeRepository)
            personal_id_type_repo = session.get_repository(PersonalIdTypeRepository)
            organization_entity = repo.get_one(id)
            if not organization_entity:
                logger.debug("Organization not found for update id=%s", id)
                raise OrganizationNotFoundError()
            before = Organization(**organization_entity.to_dict())
            set_organization_log_context(organization_entity.external_id, organization_entity.name)
            if not organization_entity.deleted_at and organization_update.deleted:
                self._assert_no_active_clients(organization_entity)
            now = datetime.now(UTC)
            organization_entity.external_id = organization_update.external_id
            organization_entity.name = organization_update.name
            organization_entity.updated_at = now
            if organization_entity.deleted_at and not organization_update.deleted:
                organization_entity.deleted_at = None
            if not organization_entity.deleted_at and organization_update.deleted:
                organization_entity.deleted_at = now

            scopes = scope_repo.get_many(organization_update.scopes)
            if len(scopes) != len(organization_update.scopes):
                raise ScopesNotFoundError()

            receive_personal_id_types = personal_id_type_repo.get_many(organization_update.receive_personal_id_types)
            if len(receive_personal_id_types) != len(organization_update.receive_personal_id_types):
                raise PersonalIdTypesNotFoundError("Not all of provided receive personal_id_types exists")

            request_personal_id_types = personal_id_type_repo.get_many(organization_update.request_personal_id_types)
            if len(request_personal_id_types) != len(organization_update.request_personal_id_types):
                raise PersonalIdTypesNotFoundError("Not all of provided request personal_id_types exists")

            organization_entity.scopes = list(scopes)
            organization_entity.receive_personal_id_types = list(receive_personal_id_types)
            organization_entity.request_personal_id_types = list(request_personal_id_types)

            set_organization_log_context(organization_entity.external_id, organization_entity.name)
            after = Organization(**organization_entity.to_dict())
        audit.organization_updated(before, after)
        return after

    def delete_one(self, id: UUID) -> Organization:
        with self.db.get_db_session() as session:
            repo = session.get_repository(OrganizationRepository)
            entity = repo.get_one(id)
            if not entity:
                logger.debug("Organization not found for update id=%s", id)
                raise OrganizationNotFoundError()
            set_organization_log_context(entity.external_id, entity.name)
            if entity.deleted_at is not None:
                return Organization(**entity.to_dict())
            self._assert_no_active_clients(entity)
            entity.updated_at = entity.deleted_at = datetime.now(tz=UTC)
            ret_value = Organization(**entity.to_dict())
            session.commit()
        audit.organization_withdrawn()
        return ret_value

    @staticmethod
    def _assert_no_active_clients(entity: OrganizationEntity) -> None:
        if [client for client in entity.clients if client.deleted_at is None]:
            logger.debug("Organization still has active clients")
            raise OrganizationHasActiveClientsError()
