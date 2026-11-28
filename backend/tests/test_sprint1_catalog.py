"""Sprint 1 - HU-004 (productos) y HU-005 (categorías y líneas)."""
import pytest

import models
from conftest import stock_of

P = "/api/products"
C = "/api/inventory/categories"


def _prod(**kw):
    body = {"name": "Producto", "code": "COD-1", "unit_cost": 5, "sale_price": 9}
    body.update(kw)
    return body


# --- HU-004 -------------------------------------------------------------------

def test_codigo_obligatorio_422(client, auth_headers, admin_a):
    h = auth_headers(admin_a)
    assert client.post(P, headers=h, json={"name": "Sin codigo"}).status_code == 422
    assert client.post(P, headers=h, json=_prod(code="")).status_code == 422
    assert client.post(P, headers=h, json=_prod(code="   ")).status_code == 422


def test_codigo_duplicado_misma_empresa_409(client, auth_headers, admin_a, manager_a):
    assert client.post(P, headers=auth_headers(admin_a), json=_prod()).status_code == 201
    assert client.post(P, headers=auth_headers(manager_a), json=_prod(name="Otro")).status_code == 409


def test_mismo_codigo_en_otra_empresa_permitido(client, auth_headers, admin_a, admin_b):
    assert client.post(P, headers=auth_headers(admin_a), json=_prod()).status_code == 201
    assert client.post(P, headers=auth_headers(admin_b), json=_prod()).status_code == 201


def test_editar_a_codigo_existente_409(client, auth_headers, admin_a):
    h = auth_headers(admin_a)
    client.post(P, headers=h, json=_prod(code="A-1"))
    b = client.post(P, headers=h, json=_prod(code="B-1", name="B")).json()
    assert client.put(f"{P}/{b['id']}", headers=h, json={"code": "A-1"}).status_code == 409
    assert client.put(f"{P}/{b['id']}", headers=h, json={"code": "B-1", "name": "B2"}).status_code == 200


def test_stock_inicial_genera_movimiento_in(client, auth_headers, db, admin_a):
    r = client.post(P, headers=auth_headers(admin_a), json=_prod(stock=10))
    assert r.status_code == 201 and r.json()["stock"] == 10
    movs = db.query(models.InventoryMovement).filter_by(product_id=r.json()["id"]).all()
    assert len(movs) == 1
    m = movs[0]
    assert (m.movement_type, m.quantity, m.previous_stock, m.new_stock) == ("in", 10, 0, 10)
    assert m.reason == "Stock inicial" and m.user_id == admin_a.id and m.company_id == admin_a.company_id


def test_stock_inicial_cero_no_genera_movimiento(client, auth_headers, db, admin_a):
    r = client.post(P, headers=auth_headers(admin_a), json=_prod(stock=0))
    assert r.status_code == 201
    assert db.query(models.InventoryMovement).filter_by(product_id=r.json()["id"]).count() == 0


def test_codigo_duplicado_no_deja_movimiento_huerfano(client, auth_headers, db, admin_a):
    h = auth_headers(admin_a)
    client.post(P, headers=h, json=_prod(stock=3))
    client.post(P, headers=h, json=_prod(stock=7, name="Dup"))
    assert db.query(models.InventoryMovement).count() == 1


def test_put_con_stock_rechazado_422_y_no_cambia(client, auth_headers, db, admin_a, product_a):
    r = client.put(f"{P}/{product_a.id}", headers=auth_headers(admin_a), json={"stock": 999})
    assert r.status_code == 422
    assert stock_of(db, product_a.id) == 10


def test_editar_no_cambia_el_stock(client, auth_headers, db, admin_a, product_a):
    r = client.put(f"{P}/{product_a.id}", headers=auth_headers(admin_a),
                   json={"name": "Renombrado", "sale_price": 30, "stock_minimum": 4})
    assert r.status_code == 200 and r.json()["name"] == "Renombrado" and r.json()["stock"] == 10
    assert stock_of(db, product_a.id) == 10


def test_producto_inactivo_no_se_edita_404(client, auth_headers, admin_a, product_a):
    h = auth_headers(admin_a)
    assert client.delete(f"{P}/{product_a.id}", headers=h).status_code == 204
    assert client.put(f"{P}/{product_a.id}", headers=h, json={"name": "x"}).status_code == 404
    assert client.put(f"{P}/{product_a.id}", headers=h, json={"is_active": True}).status_code == 404


@pytest.mark.parametrize("value", ["A", "B", "C", None])
def test_manual_abc_valores_validos(client, auth_headers, admin_a, value):
    r = client.post(P, headers=auth_headers(admin_a), json=_prod(manual_abc=value))
    assert r.status_code == 201 and r.json()["manual_abc"] == value


@pytest.mark.parametrize("value", ["D", "a", "AB", "", "1"])
def test_manual_abc_invalido_422(client, auth_headers, admin_a, value):
    assert client.post(P, headers=auth_headers(admin_a), json=_prod(manual_abc=value)).status_code == 422


def test_editar_manual_abc(client, auth_headers, admin_a, product_a):
    h = auth_headers(admin_a)
    assert client.put(f"{P}/{product_a.id}", headers=h, json={"manual_abc": "B"}).json()["manual_abc"] == "B"
    assert client.put(f"{P}/{product_a.id}", headers=h, json={"manual_abc": "Z"}).status_code == 422
    assert client.put(f"{P}/{product_a.id}", headers=h, json={"manual_abc": None}).json()["manual_abc"] is None


def test_manual_abc_restriccion_en_base_de_datos(db, company_a):
    from sqlalchemy.exc import IntegrityError
    db.add(models.Product(company_id=company_a.id, name="x", code="X", manual_abc="Z"))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_busqueda_por_codigo(client, auth_headers, admin_a):
    h = auth_headers(admin_a)
    client.post(P, headers=h, json=_prod(code="BRA-001", name="Brasier"))
    client.post(P, headers=h, json=_prod(code="PAN-002", name="Panty"))
    r = client.get(P, headers=h, params={"search": "bra-0"})
    assert [p["code"] for p in r.json()] == ["BRA-001"]
    r = client.get(P, headers=h, params={"search": "panty"})
    assert [p["code"] for p in r.json()] == ["PAN-002"]


def test_busqueda_trata_comodines_como_texto(client, auth_headers, admin_a):
    h = auth_headers(admin_a)
    client.post(P, headers=h, json=_prod(code="A-1", name="Uno"))
    assert client.get(P, headers=h, params={"search": "%"}).json() == []
    assert client.get(P, headers=h, params={"search": "_"}).json() == []


def test_busqueda_no_cruza_empresas(client, auth_headers, admin_a, admin_b):
    client.post(P, headers=auth_headers(admin_b), json=_prod(code="SECRETO-9"))
    assert client.get(P, headers=auth_headers(admin_a), params={"search": "SECRETO"}).json() == []


def test_cajero_no_crea_pero_lee(client, auth_headers, cashier_a):
    h = auth_headers(cashier_a)
    assert client.post(P, headers=h, json=_prod()).status_code == 403
    assert client.get(P, headers=h).status_code == 200


# --- HU-005 -------------------------------------------------------------------

def test_crear_categoria_con_linea(client, auth_headers, admin_a):
    r = client.post(C, headers=auth_headers(admin_a), json={"name": "Lencería", "line": "Pasillo 3"})
    assert r.status_code == 201
    assert r.json()["line"] == "Pasillo 3" and r.json()["product_count"] == 0


def test_editar_categoria(client, auth_headers, admin_a, category_a):
    r = client.put(f"{C}/{category_a.id}", headers=auth_headers(admin_a),
                   json={"name": "Nueva", "description": "desc", "line": "Estante B"})
    assert r.status_code == 200
    assert (r.json()["name"], r.json()["description"], r.json()["line"]) == ("Nueva", "desc", "Estante B")


def test_editar_categoria_de_otra_empresa_404(client, auth_headers, db, admin_b, category_a):
    r = client.put(f"{C}/{category_a.id}", headers=auth_headers(admin_b), json={"name": "Hack"})
    assert r.status_code == 404
    db.expire_all()
    assert db.get(models.Category, category_a.id).name == "Cat A"


def test_editar_categoria_inexistente_404(client, auth_headers, admin_a):
    assert client.put(f"{C}/99999", headers=auth_headers(admin_a), json={"name": "x"}).status_code == 404


def test_nombre_duplicado_al_crear_409(client, auth_headers, admin_a, category_a):
    assert client.post(C, headers=auth_headers(admin_a), json={"name": "Cat A"}).status_code == 409
    assert client.post(C, headers=auth_headers(admin_a), json={"name": "  cat a "}).status_code == 409


def test_nombre_duplicado_al_editar_409(client, auth_headers, admin_a, category_a, make_category, company_a):
    otra = make_category(company_a, "Otra")
    assert client.put(f"{C}/{otra.id}", headers=auth_headers(admin_a), json={"name": "Cat A"}).status_code == 409


def test_editar_conservando_su_propio_nombre_ok(client, auth_headers, admin_a, category_a):
    r = client.put(f"{C}/{category_a.id}", headers=auth_headers(admin_a), json={"name": "Cat A", "line": "L1"})
    assert r.status_code == 200


def test_mismo_nombre_en_otra_empresa_permitido(client, auth_headers, admin_b, category_a):
    assert client.post(C, headers=auth_headers(admin_b), json={"name": "Cat A"}).status_code == 201


def test_nombre_vacio_422(client, auth_headers, admin_a):
    assert client.post(C, headers=auth_headers(admin_a), json={"name": "  "}).status_code == 422


def test_eliminar_categoria_con_productos_activos_409(client, auth_headers, db, admin_a, category_a,
                                                       make_product, company_a):
    make_product(company_a, "P", category_id=category_a.id)
    r = client.delete(f"{C}/{category_a.id}", headers=auth_headers(admin_a))
    assert r.status_code == 409 and "producto" in r.json()["detail"]
    assert db.get(models.Category, category_a.id) is not None


def test_eliminar_categoria_sin_productos_activos(client, auth_headers, db, admin_a, category_a,
                                                   make_product, company_a):
    p = make_product(company_a, "P", category_id=category_a.id, is_active=False)
    cat_id, prod_id = category_a.id, p.id
    assert client.delete(f"{C}/{cat_id}", headers=auth_headers(admin_a)).status_code == 204
    db.expire_all()
    assert db.query(models.Category).filter_by(id=cat_id).first() is None
    assert db.get(models.Product, prod_id).category_id is None  # el producto inactivo se conserva


def test_eliminar_categoria_de_otra_empresa_404(client, auth_headers, admin_b, category_a):
    assert client.delete(f"{C}/{category_a.id}", headers=auth_headers(admin_b)).status_code == 404


def test_categoria_vuelve_a_ser_eliminable_al_quitar_producto(client, auth_headers, admin_a, category_a,
                                                               make_product, company_a):
    h = auth_headers(admin_a)
    p = make_product(company_a, "P", category_id=category_a.id)
    assert client.delete(f"{C}/{category_a.id}", headers=h).status_code == 409
    client.delete(f"{P}/{p.id}", headers=h)
    assert client.delete(f"{C}/{category_a.id}", headers=h).status_code == 204


def test_listado_incluye_conteo_de_productos_activos(client, auth_headers, admin_a, category_a, make_category,
                                                      make_product, company_a):
    make_category(company_a, "Vacía")
    make_product(company_a, "P1", category_id=category_a.id)
    make_product(company_a, "P2", category_id=category_a.id)
    make_product(company_a, "P3", category_id=category_a.id, is_active=False)
    r = client.get(C, headers=auth_headers(admin_a))
    counts = {c["name"]: c["product_count"] for c in r.json()}
    assert counts == {"Cat A": 2, "Vacía": 0}


def test_filtro_por_linea(client, auth_headers, admin_a, make_category, make_product, company_a):
    h = auth_headers(admin_a)
    c1 = make_category(company_a, "Lencería")
    c2 = make_category(company_a, "Medias")
    c3 = make_category(company_a, "Sin línea")
    client.put(f"{C}/{c1.id}", headers=h, json={"line": "Pasillo 1"})
    client.put(f"{C}/{c2.id}", headers=h, json={"line": "Pasillo 2"})
    make_product(company_a, "Brasier", code="B1", category_id=c1.id)
    make_product(company_a, "Panty", code="B2", category_id=c1.id)
    make_product(company_a, "Media", code="B3", category_id=c2.id)
    make_product(company_a, "Suelto", code="B4", category_id=c3.id)
    make_product(company_a, "Huérfano", code="B5")
    r = client.get(P, headers=h, params={"line": "Pasillo 1"})
    assert {p["name"] for p in r.json()} == {"Brasier", "Panty"}
    r = client.get(P, headers=h, params={"line": "pasillo 2"})
    assert [p["name"] for p in r.json()] == ["Media"]
    assert client.get(P, headers=h, params={"line": "Inexistente"}).json() == []
    assert len(client.get(P, headers=h).json()) == 5


def test_filtro_por_linea_no_cruza_empresas(client, auth_headers, db, admin_a, make_category, make_product,
                                            company_b):
    cat = make_category(company_b, "Cat B")
    cat.line = "Pasillo 1"
    db.commit()
    make_product(company_b, "De B", code="X1", category_id=cat.id)
    r = client.get(P, headers=auth_headers(admin_a), params={"line": "Pasillo 1"})
    assert r.json() == []


def test_filtro_linea_combinado_con_busqueda(client, auth_headers, db, admin_a, make_category, make_product,
                                             company_a):
    c = make_category(company_a, "Cat")
    c.line = "L1"
    db.commit()
    make_product(company_a, "Brasier", code="B1", category_id=c.id)
    make_product(company_a, "Panty", code="P1", category_id=c.id)
    r = client.get(P, headers=auth_headers(admin_a), params={"line": "L1", "search": "P1"})
    assert [p["name"] for p in r.json()] == ["Panty"]


def test_producto_expone_categoria_con_linea(client, auth_headers, admin_a, category_a):
    h = auth_headers(admin_a)
    client.put(f"{C}/{category_a.id}", headers=h, json={"line": "L9"})
    p = client.post(P, headers=h, json=_prod(category_id=category_a.id)).json()
    assert p["category"]["line"] == "L9"


def test_cajero_no_edita_categorias_403(client, auth_headers, cashier_a, category_a):
    assert client.put(f"{C}/{category_a.id}", headers=auth_headers(cashier_a), json={"name": "x"}).status_code == 403


def test_encargado_puede_editar_categorias(client, auth_headers, manager_a, category_a):
    assert client.put(f"{C}/{category_a.id}", headers=auth_headers(manager_a), json={"line": "Z"}).status_code == 200


def test_codigo_duplicado_sin_distinguir_mayusculas_409(client, auth_headers, admin_a):
    h = auth_headers(admin_a)
    assert client.post(P, headers=h, json=_prod(code="abc-1")).status_code == 201
    r = client.post(P, headers=h, json=_prod(code=" ABC-1 ", name="Otro"))
    assert r.status_code == 409 and "Ya existe" in r.json()["detail"]


def test_codigo_de_producto_eliminado_mensaje_claro(client, auth_headers, admin_a):
    h = auth_headers(admin_a)
    p = client.post(P, headers=h, json=_prod(code="DEL-9")).json()
    client.delete(f"{P}/{p['id']}", headers=h)
    r = client.post(P, headers=h, json=_prod(code="del-9", name="Nuevo"))
    assert r.status_code == 409
    assert r.json()["detail"] == "El código ya pertenece a un producto eliminado; usa otro código"
