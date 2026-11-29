# Sprint 5: Revisión (Sprint Review)

**Fecha:** 29/11/2026 · **Rama:** `feature/modulos-tesis`

**Incremento 5 (Tabla 11):** HU-017, HU-018 y HU-019 completadas, con 18 puntos. Se completó también el recálculo nocturno de SS y ROP, que había quedado pendiente del Sprint 4. Con este incremento queda cubierto el **tercer objetivo específico (O.E.3)**: la detección automática del capital inmovilizado.

## Resultado por historia

| Historia | Resultado | Evidencia principal |
|---|---|---|
| HU-017. Alertas de punto de reorden | Hecha | Corresponde al paso 10 de la Tabla 36. Si stock ≤ ROP, se genera una alerta de reposición, sin duplicados mientras haya una abierta (D-23). La alerta se resuelve sola cuando el stock supera el ROP. Hay una campana con el contador de alertas no leídas y una pantalla «Alertas» con pestañas para reposición y stock muerto; esta última solo la ve la administradora. Las alertas se pueden marcar como leídas, y queda registrado el usuario y la fecha. El encargado solo ve las de reposición. |
| HU-018. Detección de productos sin rotación | Hecha | `services/dead_stock.py` implementa la Tabla 37 al pie de la letra, con las decisiones D-09, D-21, D-22 y D-24. Tiene umbrales de 90, 180 y 365 días y un análisis en vivo que no guarda datos. La detección se registra de forma manual o diaria (02:30, hora de Lima) y genera alertas de stock muerto sin duplicados. Solo una ejecución con el umbral de la empresa resuelve las alertas que ya no aplican. El mismo job diario recalcula SS, ROP y las alertas de reposición. |
| HU-019. Valorización del capital inmovilizado | Hecha | Muestra el valor total inmovilizado, el valor del inventario, el porcentaje (indicador de la Tabla 3) y la mayor antigüedad sin rotación. La pantalla «Capital inmovilizado» sigue la Figura 26: tarjetas, selector de umbral, tabla con la categoría ABC, la fecha de la última venta y el valor, además del historial de detecciones. |

## Verificación con los datos de prueba (navegador)

| Dato | Cálculo manual | Sistema |
|---|---|---|
| MED-001: última venta 30/06/2026 y hoy 29/11/2026 | 152 días sin rotación | 152 |
| Valor inmovilizado de MED-001: 120 × 4.50 | S/ 540.00 | S/ 540.00 |
| Inventario valorizado: 50×12 + 20×35 + 120×4.50 + 80×8 | S/ 2,480.00 | S/ 2,480.00 |
| Porcentaje inmovilizado: 540 ÷ 2,480 | 21.77 % | 21.77 % |
| Umbral de 180 días | Ningún producto (152 < 180) | Ninguno |

- «Registrar detección» guardó la ejecución y generó **una** alerta: «MED-001 Medias Térmicas x2: 152 días sin rotación, S/ 540.00 inmovilizados».
- Una segunda ejecución no duplicó la alerta (quedaron 2 ejecuciones y 1 alerta).
- La campana mostró 1 alerta no leída.

QA recalculó a mano, de punta a punta, un escenario de 9 productos. El total fue S/ 637.50 sobre S/ 817.50, es decir 77.98 %, con un máximo de 400 días, e incluyó todos los casos límite. También probó el ciclo completo de una alerta de reposición. Todo coincidió.

## Control de calidad
- **Pruebas del Sprint:** 52 del desarrollo, entre ellas 10 unitarias de `detect_dead_stock` calculadas a mano, y 16 de QA.
- **Defectos:** no hubo de severidad alta ni media. Se corrigieron dos observaciones de severidad baja:
  - una ejecución con otro umbral ya no resuelve las alertas vigentes;
  - se reforzó una verificación débil en una prueba.

  Se aceptó una tercera: un FK sin cascada, que no tiene efecto porque los productos se desactivan y no se eliminan.
- **Resultado final:**
  - `698 passed`;
  - `alembic check` sin diferencias (migración `0007_alerts_dead_stock`);
  - `npm run build` correcto.

## Datos generados en el entorno de desarrollo
Dos ejecuciones manuales de detección y una alerta de stock muerto de MED-001. Ambas derivan del lote de prueba `DATOS_DE_PRUEBA_demo.csv`.

## Cambios de modelo (migración 0007)
- `alerts`
- `dead_stock_runs`
- `dead_stock_records`
