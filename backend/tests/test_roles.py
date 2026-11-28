"""T6: permisos por rol (403 donde corresponde, 2xx donde está permitido)."""
import pytest

ALL_COMPANY = {"admin_a", "manager_a", "cashier_a"}
ADMIN_MANAGER = {"admin_a", "manager_a"}
ADMIN_CASHIER = {"admin_a", "cashier_a"}
ADMIN_ONLY = {"admin_a"}

# (nombre, método, ruta (usa {pid}), cuerpo (usa {pid}), roles permitidos)
MATRIX = [
    ("products_list",   "GET",    "/api/products",                None, ALL_COMPANY),
    ("products_get",    "GET",    "/api/products/{pid}",          None, ALL_COMPANY),
    ("products_create", "POST",   "/api/products",                {"name": "Nuevo", "code": "NUE-1"}, ADMIN_MANAGER),
    ("products_update", "PUT",    "/api/products/{pid}",          {"name": "Editado"}, ADMIN_MANAGER),
    ("products_delete", "DELETE", "/api/products/{pid}",          None, ADMIN_MANAGER),
    ("cats_list",       "GET",    "/api/inventory/categories",    None, ALL_COMPANY),
    ("cats_create",     "POST",   "/api/inventory/categories",    {"name": "Nueva"}, ADMIN_MANAGER),
    ("movs_list",       "GET",    "/api/inventory/movements",     None, ADMIN_MANAGER),
    ("movs_create",     "POST",   "/api/inventory/movements",
        {"product_id": "{pid}", "movement_type": "in", "quantity": 1}, ADMIN_MANAGER),
    ("sales_list",      "GET",    "/api/sales",                   None, ADMIN_CASHIER),
    ("sales_today",     "GET",    "/api/sales/today",             None, ADMIN_CASHIER),
    ("sales_cierre",    "GET",    "/api/sales/cierre",            None, ADMIN_CASHIER),
    ("sales_create",    "POST",   "/api/sales",
        {"items": [{"product_id": "{pid}", "quantity": 1}]}, ADMIN_CASHIER),
    ("dashboard",       "GET",    "/api/inventory/dashboard",     None, ADMIN_ONLY),
    ("company_info",    "GET",    "/api/inventory/company-info",  None, ALL_COMPANY),
]

ROLES = ["admin_a", "manager_a", "cashier_a", "superadmin"]


def _fill(obj, pid):
    if isinstance(obj, str):
        return pid if obj == "{pid}" else obj.replace("{pid}", str(pid))
    if isinstance(obj, dict):
        return {k: _fill(v, pid) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_fill(v, pid) for v in obj]
    return obj


@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("name,method,path,body,allowed", MATRIX, ids=[m[0] for m in MATRIX])
def test_role_matrix(request, client, auth_headers, product_a, role, name, method, path, body, allowed):
    user = request.getfixturevalue(role)
    url = path.replace("{pid}", str(product_a.id))
    kwargs = {"headers": auth_headers(user)}
    if body is not None:
        kwargs["json"] = _fill(body, product_a.id)
    resp = client.request(method, url, **kwargs)
    if role in allowed:
        assert resp.status_code in (200, 201, 204), f"{name}/{role}: {resp.status_code} {resp.text}"
    else:
        assert resp.status_code == 403, f"{name}/{role}: {resp.status_code} {resp.text}"


def test_sin_token_401(client):
    assert client.get("/api/products").status_code == 401


def test_superadmin_crea_usuario_inventory_manager(client, auth_headers, superadmin, company_a):
    r = client.post(
        f"/api/admin/companies/{company_a.id}/users",
        json={"username": "enc1", "email": "enc1@x.com", "password": "abc12345",
              "role": "inventory_manager"},
        headers=auth_headers(superadmin),
    )
    assert r.status_code == 201, r.text
    assert r.json()["role"] == "inventory_manager"
    login = client.post("/api/auth/login", json={"username": "enc1", "password": "abc12345"})
    assert login.status_code == 200
    assert login.json()["role"] == "inventory_manager"


def test_superadmin_no_puede_asignar_rol_superadmin(client, auth_headers, superadmin, admin_a, company_a):
    h = auth_headers(superadmin)
    r = client.put(f"/api/admin/companies/{company_a.id}/users/{admin_a.id}",
                   json={"role": "superadmin"}, headers=h)
    assert r.status_code == 422
    r = client.put(f"/api/admin/companies/{company_a.id}/users/{admin_a.id}",
                   json={"role": "basura"}, headers=h)
    assert r.status_code == 422
    r = client.put(f"/api/admin/companies/{company_a.id}/users/{admin_a.id}",
                   json={"role": "inventory_manager"}, headers=h)
    assert r.status_code == 200 and r.json()["role"] == "inventory_manager"


def test_login_credenciales_incorrectas_401(client, admin_a):
    r = client.post("/api/auth/login", json={"username": "admin_a", "password": "mala"})
    assert r.status_code == 401
