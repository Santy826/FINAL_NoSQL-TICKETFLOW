from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.security import HTTPAuthorizationCredentials

from app.api.dependencies import DbDep, RedisDep, get_current_user, security
from app.api.docs import errors, ok
from app.schemas.user import LoginRequest, TokenResponse, UserCreate, UserOut
from app.services import auth_service

router = APIRouter(prefix="/api/v1/auth", tags=["Autenticación"])


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    summary="Registrar usuario",
    description=(
        "Crea una cuenta. La contraseña se guarda con hash bcrypt y nunca se devuelve. "
        "La fecha de nacimiento se usa para la restricción de edad y el reporte R-06."
    ),
    responses={
        **ok(UserOut, "Usuario creado, sin la contraseña.", 201),
        **errors(409, 422, 503, e409="Ya existe un usuario con ese correo."),
    },
)
def register(body: UserCreate, db: DbDep):
    data = body.model_dump(mode="json")
    return auth_service.registrar_usuario(db, data)


@router.post(
    "/login",
    summary="Iniciar sesión",
    description=(
        "Valida correo y contraseña y devuelve un token JWT. La sesión se guarda en Redis "
        "(clave `sesion:{token}`, 30 min), por eso el mismo token sirve en las dos instancias de la API."
    ),
    responses={
        **ok(TokenResponse, "Token de acceso y datos del usuario."),
        **errors(401, 422, 503, e401="Correo o contraseña incorrectos."),
    },
)
def login(body: LoginRequest, db: DbDep, redis_cli: RedisDep):
    return auth_service.login(db, redis_cli, body.correo, body.contrasena)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Cerrar sesión",
    description="Elimina la sesión del token en Redis; a partir de ese momento el token deja de servir.",
    responses={204: {"description": "Sesión cerrada. Sin cuerpo."}, **errors(401, 503)},
)
def logout(
    redis_cli: RedisDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(security)] = None,
    _user=Depends(get_current_user),
):
    if credentials and credentials.credentials:
        auth_service.logout(redis_cli, credentials.credentials)
