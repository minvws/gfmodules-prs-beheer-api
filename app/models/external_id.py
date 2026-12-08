import re
from enum import StrEnum
from typing import Annotated, Any, Self

from pydantic import BeforeValidator, GetCoreSchemaHandler
from pydantic.json_schema import JsonSchemaValue
from pydantic_core import core_schema

from app.models.oin import Oin

_URA_PATTERN = re.compile(r"^\d{1,8}$", re.ASCII)
_KVK_PATTERN = re.compile(r"^\d{8}$", re.ASCII)


class IdentifierType(StrEnum):
    OIN = "oin"
    URA = "ura"
    KVK = "kvk"


def _normalize(identifier_type: IdentifierType, identifier: str) -> str:
    match identifier_type:
        case IdentifierType.OIN:
            return Oin(identifier).value
        case IdentifierType.URA:
            if not _URA_PATTERN.match(identifier):
                raise ValueError(f"Invalid URA number {identifier!r}. Expected 8 digits or less.")
            return identifier.zfill(8)
        case IdentifierType.KVK:
            if not _KVK_PATTERN.match(identifier):
                raise ValueError(f"Invalid KVK number {identifier!r}. Expected 8 digits.")
            return identifier


class ExternalId:
    """
    Value object for an organization identifier that carries its type as a prefix: `<type>:<identifier>`,
    for example `oin:00000099000000001000`, `ura:12345678` or `kvk:12345678`.

    The identifier part is validated against the rules of its type. A URA shorter than 8 digits is left-padded
    with zeros.
    """

    type: IdentifierType
    identifier: str

    def __init__(self, value: Any) -> None:
        if isinstance(value, ExternalId):
            value = value.value

        if not isinstance(value, str):
            raise TypeError(f"External id must be a string, got {type(value).__name__}")

        prefix, separator, identifier = value.partition(":")
        if not separator:
            raise ValueError(f"Invalid external id {value!r}. Expected <type>:<identifier>, for example oin:<OIN>")

        try:
            self.type = IdentifierType(prefix)
        except ValueError:
            allowed = ", ".join(IdentifierType)
            raise ValueError(f"Unknown external id type {prefix!r}. Expected one of: {allowed}") from None

        self.identifier = _normalize(self.type, identifier)

    @classmethod
    def with_oin_fallback(cls, value: Any) -> Self:
        """
        Parses the value, treating a value without a type prefix as an OIN: the identifiers were OIN-only before.
        """
        if isinstance(value, Oin):
            value = value.value
        if isinstance(value, str) and ":" not in value:
            value = f"{IdentifierType.OIN}:{value}"
        return cls(value)

    @property
    def value(self) -> str:
        return f"{self.type}:{self.identifier}"

    def __str__(self) -> str:
        return self.value

    def __repr__(self) -> str:
        return f"ExternalId({self.value})"

    def __eq__(self, other: object) -> bool:
        if isinstance(other, ExternalId):
            return self.value == other.value
        return False

    def __hash__(self) -> int:
        return hash(self.value)

    @classmethod
    def __get_pydantic_core_schema__(cls, _source_type: Any, _handler: GetCoreSchemaHandler) -> core_schema.CoreSchema:
        return core_schema.no_info_plain_validator_function(
            cls._pydantic_validate,
            serialization=core_schema.to_string_ser_schema(),
        )

    @classmethod
    def _pydantic_validate(cls, value: Any) -> Self:
        if isinstance(value, cls):
            return value
        try:
            return cls(value)
        except (ValueError, TypeError) as exc:
            raise ValueError(str(exc)) from exc

    @classmethod
    def __get_pydantic_json_schema__(cls, _schema: core_schema.CoreSchema, _handler: Any) -> JsonSchemaValue:
        return {
            "type": "string",
            "pattern": r"^((oin|ura|kvk):)?.+$",
            "examples": ["oin:00000099000000001000", "ura:12345678", "kvk:12345678"],
            "description": (
                "Organization identifier prefixed with its type: 'oin:' + 20-character OIN, "
                "'ura:' + 8-digit URA number or 'kvk:' + 8-digit KVK number. A value without a type prefix is "
                "treated as an OIN."
            ),
        }


def _default_to_oin(value: Any) -> Any:
    if isinstance(value, Oin):
        return f"{IdentifierType.OIN}:{value.value}"
    if isinstance(value, str) and ":" not in value:
        return f"{IdentifierType.OIN}:{value}"
    return value


# An ExternalId field that treats a bare value as an OIN (gfmodules-coordination-private#1218)
OinFallbackExternalId = Annotated[ExternalId, BeforeValidator(_default_to_oin)]
