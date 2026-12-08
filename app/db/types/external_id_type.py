from sqlalchemy import Dialect, String, TypeDecorator

from app.models.external_id import ExternalId


class ExternalIdType(TypeDecorator[ExternalId]):
    """
    Stores an ExternalId as `<type>:<identifier>`. Values bound without a type are OINs, like the identifiers that
    were stored before (gfmodules-coordination-private#1218).
    """

    impl = String
    cache_ok = True

    def process_bind_param(self, value: ExternalId | str | None, dialect: Dialect) -> str | None:
        if value is not None:
            return ExternalId.with_oin_fallback(value).value
        return None

    def process_result_value(self, value: str | None, dialect: Dialect) -> ExternalId | None:
        if value is not None:
            return ExternalId(value)
        return None
