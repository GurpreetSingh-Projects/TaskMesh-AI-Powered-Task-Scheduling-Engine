from enum import Enum


class UserRoles(str, Enum):
    ADMIN = "ADMIN"
    USER = "USER"


class PermissionStatus(str, Enum):
    GRANTED = "granted"
    DENIED = "denied"
    UNDETERMINED = "undetermined"
