# Diccionario de trabajo (no oficial)
Elaborado a partir de los encabezados, valores observados en el CSV 2026 y capturas de la previsualización oficial (texto truncado). Las definiciones son interpretaciones operativas; no sustituyen la documentación oficial del MEF.

| Columna original | Interpretación y uso |
|---|---|
| ANO_EJE | Año fiscal (2026). |
| NIVEL_GOBIERNO_NOMBRE | Nivel de gobierno de la entidad. |
| SECTOR_NOMBRE | Sector presupuestario. |
| DEPARTAMENTO_EJECUTORA_NOMBRE | Departamento registrado para la unidad ejecutora. No equivale necesariamente al destino del gasto. |
| DEPARTAMENTO_META | Código del departamento de la meta; se cruza con el catálogo UBIGEO. |
| DEPARTAMENTO_META_NOMBRE | Nombre original registrado para la meta; en esta copia coincide con el de la ejecutora en las 675 filas y no concuerda con el código en 530. Se conserva para auditoría. |
| MARCO_PRESUPUESTAL | Marco presupuestal registrado en soles; el código usa el alias interno pim. |
| MONTO_CERTIFICADO | Importe certificado, en soles. |
| MONTO_COMPROMETIDO_ANUAL | Importe comprometido anual, en soles. |
| MONTO_DEVENGADO | Importe de obligaciones de pago reconocidas, en soles. |
| SALDO_EJECUCION | Saldo registrado; coincide con marco menos devengado en la copia analizada. |
| DISPOSITIVO_LEGAL_NOMBRE | Identificación de la norma legal; no incluida en los gráficos. |
| FECHA_PUBLICACION | Fecha de publicación registrada; no se interpreta como fecha de corte del gasto. |

Variables calculadas: saldo = suma(marco) − suma(devengado); avance = suma(devengado) / suma(marco) × 100, cuando el marco agregado es positivo. Se conservan valores negativos del marco porque forman parte del total publicado.

Fuente del catálogo departamental: https://pvica.minsa.gob.pe/ws/ubigeo (MINSA). Archivo local `datos/ubigeo_departamentos.csv`, transcrito del catálogo con tildes para presentación. El cruce por código es una decisión metodológica, no una rectificación oficial del MEF.
