"""Authentication baseline (issue #92)."""
from .models import (AuthenticationContext, CredentialPresentation, Identity)
from .platform import AuthenticationBaselinePlatform
from .service import AuthenticationFailure, AuthenticationService

__all__ = ["AuthenticationBaselinePlatform", "AuthenticationContext",
           "AuthenticationFailure", "AuthenticationService",
           "CredentialPresentation", "Identity"]
