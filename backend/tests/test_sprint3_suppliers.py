"""Sprint 3 - HU-006 (proveedores) y reactivación de productos (T7)."""
import pytest

import models

S = "/api/suppliers"


def mk(client, h, name="Textiles SAC", lead=7, **extra):
    return client.post(S, json={"name": name, "lead_time_days": lead, **extra}, headers=h)


# ─── HU-006 ──────────────────────────────────────────────────────────────────

def test_crear_proveedor_ok(client, auth_headers, admin_a, company_a):
    r = mk(client, auth_headers(admin_a), name="  Textiles SAC ", lead=10, ruc="20123456789",
           contact_name="Ana", phone="999", email="ana@x.com")
    assert r.status_code == 201
    b = r.json()
    assert b["name"] == "Textiles SAC" and b["lead_time_days"] == 10 and b["ruc"] == "20123456789"
    assert b["is_active"] is True and b["company_id"] == company_a.id and b["active_products"] == 0


@pytest.mark.parametrize("lead", [0, -1, 366, 1000])
def test_tiempo_de_entrega_fuera_de_rango_422(client, auth_headers, admin_a, lead):
    assert mk(client, auth_headers(admin_a), lead=lead).status_code == 422


@pytest.mark.parametrize("lead", [1, 365])
def test_tiempo_de_entrega_en_los_limites_ok(client, auth_headers, admin_a, lead):
    assert mk(client, auth_headers(admin_a), lead=lead).status_code == 201


def test_tiempo_de_entrega_obligatorio_y_nombre_obligatorio(client, auth_headers, admin_a):
    h = auth_headers(admin_a)
    assert client.post(S, json={"name": "X"}, headers=h).status_code == 422
    assert client.post(S, json={"name": "   ", "lead_time_days": 5}, headers=h).status_code == 422
    assert client.post(S, json={"lead_time_days": 5}, headers=h).status_code == 422


@pytest.mark.parametrize("ruc", ["1234567890", "123456789012", "2012345678a"])
def test_ruc_debe_tener_11_digitos(client, auth_headers, admin_a, ruc):
    assert mk(client, auth_headers(admin_a), ruc=ruc).status_code == 422


def test_nombre_duplicado_409_sin_distinguir_mayusculas(client, auth_headers, admin_a):
    h = auth_headers(admin_a)
    assert mk(client, h, name="Textiles SAC").status_code == 201
    assert mk(client, h, name="textiles sac").status_code == 409
    assert mk(client, h, name=" TEXTILES SAC ").status_code == 409


def test_editar_a_nombre_duplicado_409_y_mismo_nombre_ok(client, auth_headers, admin_a):
    h = auth_headers(admin_a)
    a = mk(client, h, name="Alfa").json()
    b = mk(client, h, name="Beta").json()
    assert client.put(f"{S}/{b['id']}", json={"name": "ALFA"}, headers=h).status_code == 409
    assert client.put(f"{S}/{a['id']}", json={"name": "ALFA", "lead_time_days": 3}, headers=h).status_code == 200


def test_mismo_nombre_en_otra_empresa_es_valido(client, auth_headers, admin_a, admin_b):
    assert mk(client, auth_headers(admin_a), name="Alfa").status_code == 201
    assert mk(client, auth_headers(admin_b), name="Alfa").status_code == 201


def test_proveedor_de_otra_empresa_no_se_ve(client, auth_headers, admin_a, admin_b):
    sid = mk(client, auth_headers(admin_b), name="De B").json()["id"]
    ha = auth_headers(admin_a)
    assert client.get(S, headers=ha).json() == []
    assert client.get(f"{S}/{sid}", headers=ha).status_code == 404
    assert client.put(f"{S}/{sid}", json={"name": "Hack"}, headers=ha).status_code == 404
    assert client.delete(f"{S}/{sid}", headers=ha).status_code == 404


def test_proveedor_de_otra_empresa_no_se_asigna_a_producto(client, auth_headers, admin_a, admin_b, company_a, make_product):
    sid = mk(client, auth_headers(admin_b), name="De B").json()["id"]
    ha = auth_headers(admin_a)
    r = client.post("/api/products", json={"code": "P1", "name": "P1", "supplier_id": sid}, headers=ha)
    assert r.status_code == 400
    p = make_product(company_a, "P2", code="P2")
    assert client.put(f"/api/products/{p.id}", json={"supplier_id": sid}, headers=ha).status_code == 400
    assert client.put(f"/api/products/{p.id}", json={"supplier_id": 99999}, headers=ha).status_code == 400


def test_proveedor_inactivo_no_se_asigna(client, auth_headers, admin_a):
    h = auth_headers(admin_a)
    sid = mk(client, h).json()["id"]
    assert client.put(f"{S}/{sid}", json={"is_active": False}, headers=h).json()["is_active"] is False
    r = client.post("/api/products", json={"code": "P1", "name": "P1", "supplier_id": sid}, headers=h)
    assert r.status_code == 400
    assert client.put(f"{S}/{sid}", json={"is_active": True}, headers=h).json()["is_active"] is True
    assert client.post("/api/products", json={"code": "P1", "name": "P1", "supplier_id": sid}, headers=h).status_code == 201


def test_inventory_manager_lee_pero_no_escribe(client, auth_headers, admin_a, manager_a):
    ha, hm = auth_headers(admin_a), auth_headers(manager_a)
    sid = mk(client, ha).json()["id"]
    assert client.get(S, headers=hm).status_code == 200
    assert client.get(f"{S}/{sid}", headers=hm).status_code == 200
    assert mk(client, hm, name="Otro").status_code == 403
    assert client.put(f"{S}/{sid}", json={"name": "Z"}, headers=hm).status_code == 403
    assert client.put(f"{S}/{sid}", json={"is_active": False}, headers=hm).status_code == 403
    assert client.delete(f"{S}/{sid}", headers=hm).status_code == 403


def test_cajero_y_sin_token_sin_acceso(client, auth_headers, cashier_a):
    assert client.get(S, headers=auth_headers(cashier_a)).status_code == 403
    assert client.get(S).status_code == 401


def test_producto_muestra_su_proveedor(client, auth_headers, admin_a):
    h = auth_headers(admin_a)
    sid = mk(client, h, name="Textiles SAC", lead=12).json()["id"]
    r = client.post("/api/products", json={"code": "P1", "name": "P1", "supplier_id": sid}, headers=h)
    assert r.status_code == 201
    assert r.json()["supplier_name"] == "Textiles SAC" and r.json()["supplier_lead_time_days"] == 12
    item = client.get("/api/products", headers=h).json()[0]
    assert item["supplier_id"] == sid and item["supplier_name"] == "Textiles SAC" and item["supplier_lead_time_days"] == 12
    assert client.get(f"/api/products/{item['id']}", headers=h).json()["supplier_name"] == "Textiles SAC"
    # el listado de proveedores cuenta sus productos activos
    assert client.get(S, headers=h).json()[0]["active_products"] == 1
    # quitar el proveedor
    r = client.put(f"/api/products/{item['id']}", json={"supplier_id": None}, headers=h)
    assert r.json()["supplier_id"] is None and r.json()["supplier_name"] is None


def test_editar_proveedor_actualiza_tiempo_en_productos(client, auth_headers, admin_a):
    h = auth_headers(admin_a)
    sid = mk(client, h, lead=5).json()["id"]
    client.post("/api/products", json={"code": "P1", "name": "P1", "supplier_id": sid}, headers=h)
    client.put(f"{S}/{sid}", json={"lead_time_days": 20}, headers=h)
    assert client.get("/api/products", headers=h).json()[0]["supplier_lead_time_days"] == 20


def test_listado_activos_solamente(client, auth_headers, admin_a):
    h = auth_headers(admin_a)
    a = mk(client, h, name="A").json()["id"]
    mk(client, h, name="B")
    client.put(f"{S}/{a}", json={"is_active": False}, headers=h)
    assert len(client.get(S, headers=h).json()) == 2
    assert [s["name"] for s in client.get(S, params={"active_only": True}, headers=h).json()] == ["B"]


def test_eliminar_con_productos_desactiva_y_sin_productos_borra(client, auth_headers, db, admin_a):
    h = auth_headers(admin_a)
    con = mk(client, h, name="Con productos").json()["id"]
    sin = mk(client, h, name="Sin productos").json()["id"]
    client.post("/api/products", json={"code": "P1", "name": "P1", "supplier_id": con}, headers=h)
    r = client.delete(f"{S}/{con}", headers=h)
    assert r.status_code == 200 and r.json()["deleted"] is False and r.json()["supplier"]["is_active"] is False
    assert db.query(models.Supplier).filter(models.Supplier.id == con).count() == 1
    r = client.delete(f"{S}/{sin}", headers=h)
    assert r.status_code == 200 and r.json()["deleted"] is True
    db.expire_all()
    assert db.query(models.Supplier).filter(models.Supplier.id == sin).count() == 0


# ─── T7: reactivación ────────────────────────────────────────────────────────

def _product(client, h, code="P1"):
    return client.post("/api/products", json={"code": code, "name": code}, headers=h).json()


def test_include_inactive_lista_eliminados_solo_para_administradora(client, auth_headers, admin_a, manager_a, cashier_a):
    ha = auth_headers(admin_a)
    p = _product(client, ha, "P1")
    _product(client, ha, "P2")
    client.delete(f"/api/products/{p['id']}", headers=ha)
    assert [x["code"] for x in client.get("/api/products", headers=ha).json()] == ["P2"]
    allp = client.get("/api/products", params={"include_inactive": True}, headers=ha).json()
    assert sorted((x["code"], x["is_active"]) for x in allp) == [("P1", False), ("P2", True)]
    assert client.get("/api/products", params={"include_inactive": True}, headers=auth_headers(manager_a)).status_code == 403
    assert client.get("/api/products", params={"include_inactive": True}, headers=auth_headers(cashier_a)).status_code == 403
    assert client.get("/api/products", params={"include_inactive": False}, headers=auth_headers(manager_a)).status_code == 200


def test_reactivar_producto_por_administradora_y_encargado(client, auth_headers, admin_a, manager_a):
    ha, hm = auth_headers(admin_a), auth_headers(manager_a)
    p1, p2 = _product(client, ha, "P1"), _product(client, ha, "P2")
    client.delete(f"/api/products/{p1['id']}", headers=ha)
    client.delete(f"/api/products/{p2['id']}", headers=ha)
    r = client.post(f"/api/products/{p1['id']}/reactivate", headers=ha)
    assert r.status_code == 200 and r.json()["is_active"] is True
    assert client.post(f"/api/products/{p2['id']}/reactivate", headers=hm).status_code == 200
    assert len(client.get("/api/products", headers=ha).json()) == 2


def test_reactivar_activo_409_inexistente_404_y_otra_empresa_404(client, auth_headers, admin_a, admin_b, cashier_a):
    ha = auth_headers(admin_a)
    p = _product(client, ha)
    assert client.post(f"/api/products/{p['id']}/reactivate", headers=ha).status_code == 409
    assert client.post("/api/products/99999/reactivate", headers=ha).status_code == 404
    client.delete(f"/api/products/{p['id']}", headers=ha)
    assert client.post(f"/api/products/{p['id']}/reactivate", headers=auth_headers(admin_b)).status_code == 404
    assert client.post(f"/api/products/{p['id']}/reactivate", headers=auth_headers(cashier_a)).status_code == 403


# ─── QA-2: caracteres de control rechazados con 422 ─────────────────────────

BAD = ["con\x01control", "tab\taqui", "salto\nlinea", "nul\x00", "del\x7f"]


@pytest.mark.parametrize("bad", BAD)
def test_producto_rechaza_caracteres_de_control(client, auth_headers, admin_a, bad):
    h = auth_headers(admin_a)
    for field in ("name", "code", "description"):
        body = {"code": "OK1", "name": "OK", "description": "ok"}
        body[field] = bad
        assert client.post("/api/products", json=body, headers=h).status_code == 422, field
    pid = client.post("/api/products", json={"code": "OK2", "name": "OK"}, headers=h).json()["id"]
    for field in ("name", "code", "description"):
        assert client.put(f"/api/products/{pid}", json={field: bad}, headers=h).status_code == 422, field


@pytest.mark.parametrize("bad", BAD)
def test_categoria_rechaza_caracteres_de_control(client, auth_headers, admin_a, bad):
    h = auth_headers(admin_a)
    for field in ("name", "line", "description"):
        body = {"name": "Cat"}
        body[field] = bad
        assert client.post("/api/inventory/categories", json=body, headers=h).status_code == 422, field
    cid = client.post("/api/inventory/categories", json={"name": "Cat"}, headers=h).json()["id"]
    for field in ("name", "line", "description"):
        assert client.put(f"/api/inventory/categories/{cid}", json={field: bad}, headers=h).status_code == 422, field


@pytest.mark.parametrize("bad", BAD)
def test_proveedor_rechaza_caracteres_de_control(client, auth_headers, admin_a, bad):
    h = auth_headers(admin_a)
    for field in ("name", "ruc", "contact_name", "phone", "email"):
        body = {"name": "Prov", "lead_time_days": 3}
        body[field] = bad
        assert client.post(S, json=body, headers=h).status_code == 422, field
    sid = mk(client, h).json()["id"]
    for field in ("name", "ruc", "contact_name", "phone", "email"):
        assert client.put(f"{S}/{sid}", json={field: bad}, headers=h).status_code == 422, field


@pytest.mark.parametrize("bad", BAD)
def test_usuario_y_perfil_rechazan_caracteres_de_control(client, auth_headers, admin_a, bad):
    h = auth_headers(admin_a)
    ok = {"username": "nuevo1", "email": "n@x.com", "password": "clave1234", "role": "company_user"}
    assert client.post("/api/company/users", json={**ok, "full_name": bad}, headers=h).status_code == 422
    assert client.post("/api/company/users", json={**ok, "username": "us" + bad}, headers=h).status_code == 422
    assert client.put("/api/auth/profile", json={"full_name": bad}, headers=h).status_code == 422
