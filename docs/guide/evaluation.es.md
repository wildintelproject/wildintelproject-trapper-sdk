# Evaluar un modelo de IA frente a las personas

`trapper_client.evaluation` puntúa lo que un modelo clasificó frente al resultado aprobado de cada recurso, sin CSV de
por medio. **Solo Trapper v2** (la API nueva es la que enlaza una clasificación de IA con su recurso).

```python
from trapper_client.evaluation import evaluate_ai

report = evaluate_ai(client, project=1, ai_provider=3)     # o ai_run="..."
print(report)
# 22 resources scored, 20 not predicted by the model, 1 left out without an approved result
# species                          precision  recall    f1  support
# <all>                                 1.00    0.09  0.17       22
# Lynx pardinus                         1.00    0.25  0.40        4
# ...

report.by_species        # un SpeciesScore por etiqueta: tp, fp, fn, precision, recall, f1, support
report.matrix            # un DataFrame de pandas: la verdad en las filas, la etiqueta del modelo en las columnas
report.sweep([0.3, 0.5, 0.8])     # las puntuaciones con cada umbral de confianza
report.not_predicted     # los recursos con resultado que el modelo no clasificó
report.no_truth          # los recursos que el modelo clasificó y no tienen resultado aprobado
```

Las tablas (`matrix`, `to_dataframe()`) necesitan el extra `data` (`pip install "wildintel-trapper-sdk[data]"`); lo demás
es Python normal. Para puntuar datos que ya tienes, `evaluate(truth, predictions)` toma las observaciones por recurso.

## Los criterios

Son decisiones, no hechos de Trapper. Se mantienen cortos a propósito; otra regla es otro informe.

1. **La verdad es el resultado aprobado.** De cada recurso, lo que el proyecto aceptó como su clasificación (por
   consenso o por un experto: eso es asunto del proyecto). Un recurso sin él **queda fuera** de las puntuaciones y se
   lista en `no_truth`. El SDK no hace una votación propia.
2. **Se empareja por recurso, y un modelo cada vez.** La clasificación de IA se enlaza con el recurso por su
   clasificación final. Da `ai_provider` o `ai_run`: los resultados de dos modelos mezclados darían una cifra sin
   sentido. Si el modelo tiene dos clasificaciones de un recurso (dos ejecuciones), se usa la última.
   Un recurso con resultado que el modelo nunca clasificó está **no predicho**: cuenta como fallo (no se descarta, o el
   recall saldría mejor de lo que es) y se lista en `not_predicted`.
3. **Un recurso se puntúa por las especies que tiene, no por conteo ni por animal.** Para cada recurso, el *conjunto* de
   etiquetas de la verdad frente al del modelo: en ambos es un acierto (`tp`), solo en el modelo un falso positivo
   (`fp`), solo en la verdad un falso negativo (`fn`). Sin cajas, emparejar un animal del modelo con uno de las personas
   sería adivinar, y los conteos difieren aunque las especies coincidan. Un recurso sin observaciones, o una observación
   de tipo `blank`, es la etiqueta `blank`; `human` y `vehicle` son etiquetas propias.
4. **Las especies que el modelo o el proyecto no tienen son filas propias.** Una que la verdad tiene y el modelo no dio
   es un falso negativo. Una que el modelo dio y la verdad no tiene es un falso positivo, con su propia fila.
   `normalize` lleva las especies a un rango superior antes de comparar, con una función que das tú:

   ```python
   evaluate_ai(client, 1, ai_provider=3, normalize=lambda name: name.split()[0])   # comparar por género
   ```
5. **Confianza.** Una predicción por debajo de `threshold` es no predicción. Una observación sin confianza siempre la
   supera. `sweep()` muestra cómo se mueven la precisión y el recall al subirla.

## Leer la matriz

Las filas son la verdad y las columnas la etiqueta del modelo. Cuando un recurso tiene **exactamente una** etiqueta mal a
cada lado (las personas dijeron lince, el modelo zorro) se cuenta la celda `(lince, zorro)`: no hay nada que adivinar.
Cuando hay más en un lado que en el otro, no se puede emparejar: cada etiqueta que el modelo no dio va a la columna
`<no prediction>` y cada una que añadió va a la fila `<not in truth>`. Las puntuaciones de cada etiqueta (`by_species`)
no dependen de este emparejamiento; salen de los conjuntos.

## Lo que queda fuera

Puntuar por caja o por conteo, una verdad distinta del resultado aprobado (la anotación de una persona) y los vídeos.
