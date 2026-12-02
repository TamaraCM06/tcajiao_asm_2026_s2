# Repetición de perturbación +2°: revisión parcial (1/3)

Fuente: captura `mejoras/pert2/PID_pert2_m35_20261202_101541_827347_66ba084b`.
CSV y JSON contrastados con `metricas_control.py`, sigma relativo medido y el plan del lote.

- Captura completa: 197 muestras producidas, enviadas y recibidas; CSV idéntico a las filas numéricas del serial. Sin NaN, líneas inválidas ni vencimientos perdidos. Periodo efectivo 19,996–20,293 ms; 40 pulsos rechazados (no son filas perdidas).
- Perfil y mejora coinciden con el plan. Offset +2° registrado desde 1,301836 s hasta 2,901840 s, 81 muestras; máximo ordenado 139,215°. No se cambió código.
- RPM inicial de la rampa: 1804,0; IAE 324,5 RPM·s; RMSE 151,2 RPM; sesgo −109,3 RPM; saturación 1,53 %; primer cero a 2,921836 s, referencia todavía 232,0 RPM.
- Hay una caída de velocidad antes de la perturbación: a 0,521836 s, 1141,7 RPM frente a 1672,0 RPM de referencia, error −530,2 RPM. El PID libera durante dos muestras (0,522 y 0,542 s, u = 0 y offset = 0). Este máximo global no lo causó el módulo de perturbación, que aún estaba desactivado. El registro no identifica por sí solo una causa física o de medición; no se diagnostica un fallo de firmware.
- Error medio en los 0,5 s previos: −42,8 RPM. Tras el escalón, dentro del tramo evaluado, error medio −131,7 RPM y máximo absoluto 317,7 RPM. La orden normalizada media pasa de 0,1445 en esa ventana previa a 0,1365 en el tramo posterior; ventanas y velocidades distintas, sin atribución causal aislada. No hay liberación completa después del escalón dentro del tramo evaluado.
- Primer retorno a banda durante cinco muestras: 0,28 s después del inicio de perturbación. Posteriormente hay 42 muestras fuera de banda entre las 67 restantes desde ese retorno; no fue recuperación sostenida.
- Cierre `disco_detenido`, STOP confirmado y STATUS final con motor 0 y servo a 90°.

La captura es válida para conservar y continuar las dos repeticiones del mismo protocolo. La compensación observada es parcial; no se afirma rechazo satisfactorio. La irregularidad previa limita la atribución de las métricas globales exclusivamente a +2°. Todavía no hay promedio de tres repeticiones ni conclusión de superioridad frente a +3°.
