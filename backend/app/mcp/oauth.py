"""Optional OAuth resource server for a single owner and an external issuer."""

from urllib.parse import urlsplit

import jwt
from fastapi import HTTPException, Request
from pydantic import SecretStr

from app.auth.security import API_KEY_PREFIX
from app.core.config import Settings

PATH = "/api/v1/mcp"
METADATA = "/.well-known/oauth-protected-resource" + PATH
SCOPE = "gallery.manage"


class OAuth:
    def __init__(self, config: Settings):
        origin = config.mcp_public_origin.rstrip("/")
        self.resource = origin + PATH
        self.metadata_url = origin + METADATA
        self.issuer = config.mcp_oauth_issuer
        self.owner = config.mcp_oauth_subject
        self.key = config.mcp_oauth_api_key
        jwks_url = config.mcp_oauth_jwks_url

        for value in (origin, self.issuer, jwks_url):
            url = urlsplit(value)
            if (
                url.scheme != "https"
                or not url.hostname
                or url.username is not None
                or url.query
                or url.fragment
                or not value.isascii()
                or any(c.isspace() or c in '"\\' for c in value)
            ):
                raise ValueError(
                    "MCP OAuth requires HTTPS URLs without credentials, query or fragment."
                )
        if (
            urlsplit(origin).path
            or not self.owner
            or not self.key.get_secret_value().startswith(API_KEY_PREFIX)
        ):
            raise ValueError(
                "Configure the MCP public origin, owner subject and dedicated API key."
            )
        self.jwks = jwt.PyJWKClient(jwks_url, timeout=5)

    @classmethod
    def configured(cls, config: Settings) -> "OAuth | None":
        if any(
            (
                config.mcp_public_origin,
                config.mcp_oauth_issuer,
                config.mcp_oauth_subject,
                config.mcp_oauth_jwks_url,
                config.mcp_oauth_api_key.get_secret_value(),
            )
        ):
            return cls(config)
        return None

    def authorize(self, token: str) -> SecretStr | None:
        """Only the configured owner's resource-bound access token maps to a gallery key."""
        try:
            signing_key = self.jwks.get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                audience=self.resource,
                issuer=self.issuer,
                subject=self.owner,
                options={"require": ["exp", "iat", "sub", "scope"]},
            )
        except (jwt.PyJWTError, ValueError, TypeError, OSError):
            return None
        scope = claims["scope"]
        if isinstance(scope, str) and SCOPE in scope.split():
            return self.key
        return None


def metadata(request: Request) -> dict:
    oauth = request.app.state.mcp_oauth
    if oauth is None:
        raise HTTPException(404)
    return {
        "resource": oauth.resource,
        "authorization_servers": [oauth.issuer],
        "scopes_supported": [SCOPE],
        "bearer_methods_supported": ["header"],
    }
