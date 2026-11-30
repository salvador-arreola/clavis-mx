import logging

import firebase_admin
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from firebase_admin import auth

from .access import Access, resolve

log = logging.getLogger(__name__)
bearer = HTTPBearer(auto_error=False)


def ensure_firebase() -> None:
    if not firebase_admin._apps:
        firebase_admin.initialize_app()


def current_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> dict:
    if credentials is None:
        raise HTTPException(401, "Inicia sesión")
    ensure_firebase()
    try:
        return auth.verify_id_token(credentials.credentials, check_revoked=True)
    except auth.CertificateFetchError:
        log.exception("No se pudieron obtener las llaves de Firebase")
        raise HTTPException(503, "Autenticación no disponible")
    except (auth.InvalidIdTokenError, auth.UserDisabledError, ValueError):
        raise HTTPException(401, "Sesión inválida o expirada")


def current_access(token: dict = Depends(current_token)) -> Access:
    # Recomputed on every call: removing someone from OWNER_EMAILS takes effect here right away.
    return resolve(token)


def require_role(*roles: str):
    def check(access: Access = Depends(current_access)) -> Access:
        if access.role not in roles:
            raise HTTPException(403, "No tienes permiso para esta acción")
        return access

    return check
