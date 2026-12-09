# PARVADA-EN-CÓDIGO

Instalación interactiva donde un algoritmo detecta y clasifica palomas en video, y la persona responde dibujando una paloma a mano que se proyecta junto a ellas y se lleva impresa en una boleta.

<img width="1028" height="702" alt="Captura de pantalla 2026-11-23 094547" src="https://github.com/user-attachments/assets/c1d7a4b5-dd06-466c-928f-327cea089377" />


## Acerca del proyecto

- **Grupo 06** 
- Curso: Taller 4: Problema y concepto, DIS09221_C07, 2026-2
- Docentes: Carolina Pino y Felipe Roa
- Ayudante: Santiago Gaete
- Tema asignado: Mascotas, simulación y apariencia
- Lugar asignado: Plaza de Armas
### Integrantes

| Nombre | GitHub | Rol |
| :--- | :--- | :--- |
| Florencia Alvarado | [usuario-github](https://github.com/usuario-github) | investigación y prototipo |
| Fernanda Aceituno | [usuario-github](https://github.com/usuario-github) | investigación y prototipo |
| Rocío Díaz | [usuario-github](https://github.com/usuario-github) | código y electrónica |
| Catalina Toledo | [usuario-github](https://github.com/usuario-github) | código y prototipo |

### Entregables

- [Video](https://youtube.com/) <!-- COMPLETAR enlace -->
- [Ficha tabloide](./entregables/ficha-tabloide.pdf)
- [Código](./entregables/codigo/FINAL.py)

### Ficha tabloide

| 01 · Descripción | 02 · Implementación |
| :---: | :---: |
| ![Ficha tabloide, página 1: descripción](./entregables/ficha-tabloide/pagina-1.png) | ![Ficha tabloide, página 2: implementación](./entregables/ficha-tabloide/pagina-2.png) |

| 03 · Fundamentación | 04 · Sistema |
| :---: | :---: |
| ![Ficha tabloide, página 3: fundamentación](./entregables/ficha-tabloide/pagina-3.png) | ![Ficha tabloide, página 4: sistema](./entregables/ficha-tabloide/pagina-4.png) |
  
## Concepto

**Concepto aplicado**: El diálogo entre lo análogo y lo digital. Mientras el algoritmo observa y clasifica, el trazo hecho a mano devuelve la huella humana como protagonista.

### Descripción

La instalación proyecta videos de palomas sobre los que un algoritmo (YOLO) dibuja cajas, números y etiquetas: las convierte en datos. Cuando una persona se acerca, puede dibujar su propia paloma en una página web. Ese dibujo aparece sobre el video, conviviendo con las palomas reales, y se imprime como una boleta que la persona se lleva.

### Implementación

1. El video de palomas se reproduce en loop con el sonido ambiente en volumen bajo.
2. La persona se acerca (≤ 30 cm del sensor): sube el volumen y se inicia o avanza la proyección.
3. Dibuja una paloma en una página web desde el iPad.
4. El dibujo se proyecta sobre el video durante 15 segundos.
5. El código lo convierte a blanco y negro y lo imprime como boleta, con fecha, hora y una frase.

- **Input**: dibujo de la persona (página web en iPad) y distancia (sensor ultrasónico HC-SR04 en un ESP32).
- **Procesamiento**: detección y seguimiento de palomas con YOLO, clasificación entre caminando y aleteando, y composición del dibujo y la boleta (Python).
- **Output**: proyección con cajas y contador sobre las palomas, dibujo superpuesto, sonido que reacciona a la cercanía y boleta impresa en mini impresora térmica.

### Fundamentación

Las palomas eran el animal más presente en nuestras salidas a terreno y, a la vez, el más ignorado: convivían con las personas sin ser mascota de nadie. Quisimos devolverles la atención, contraponiendo la mirada del algoritmo, que las clasifica, con la de una persona que las dibuja. Es relevante porque nos invita a volver a mirar lo cotidiano, a lo que nos acompaña cada día pero no le tomamos suficiente atención, ignorando que también son parte de nuestro entorno y compañeros de convivencia.

### Persona Usuaria Objetivo

Público general, que se detiene a mirar y es invitado a participar. La interacción es breve, intuitiva y deja un objeto: la boleta.

## Contexto y problema

### Trabajo de campo

Como inicio, nos tocó Plaza de Armas. Fuimos el 23 de Octubre solo a observar. Lo que más encontramos fueron palomas: eran la mayoría de los animales presentes, y se adueñaban del lugar. Se adaptan a las personas o, más bien, nosotras nos adaptamos a ellas: tratando de evitarlas, esquivando su aleteo y observando cómo se paraban en las ramas de los árboles.

Lo que nos interesó fue su comportamiento y, sobre todo cómo nos comportábamos nosotras a su alrededor. Además, notamos que mucha gente las ve como un estorbo: son un animal de cierta forma abandonado por la persona común, sin un objetivo claro como cuando eran mensajeras de guerra. Por eso decidimos hacerlas el centro de nuestro proyecto.

![trabajo de campo](./imagenes/campo.jpg)

### Problema u oportunidad

Las palomas son el animal más presente del espacio público y, a la vez, uno de los más ignorados. En nuestra visita a la Plaza de Armas, las personas las esquivaban, las espantaban o las veían como un estorbo, sin detenerse a mirarlas. Esto refleja una atención perdida hacia lo cotidiano. La oportunidad está en volver a hacerlas visibles, poniendo frente a frente la mirada del algoritmo, que las detecta y clasifica, y la de una persona, que las dibuja.

### Objetivos

1. Hacer visibles a las palomas, un animal cotidiano que las personas suelen ignorar, invitando al público a detenerse a observarlas.
2. Contraponer la mirada del algoritmo, que detecta y clasifica, con la de la persona, que dibuja y recuerda.
3. Devolver un objeto físico, la boleta, que traslade la experiencia digital a algo que se pueda guardar.

### Objetivos de Desarrollo Sostenible

- **[ODS 9: Industria, Innovación e Infraestructura](https://www.un.org/sustainabledevelopment/es/sustainable-development-goals/)**. 

## Sistema

### Esquema general

<img width="3080" height="1820" alt="Esquema general" src="https://github.com/user-attachments/assets/91edbf34-765d-4d40-a419-124fc9120b15" />

### Esquema electrónico

<img width="3256" height="1632" alt="Diagrama del sistema electrónico" src="https://github.com/user-attachments/assets/8832b598-7913-4e39-acf2-afcebf01618a" />

### Bill of materials

| Componente | Valor o modelo | Cantidad | Precio unitario | Subtotal | Link de compra |
| :--- | :--- | :---: | ---: | ---: | :--- |
| Microcontrolador | ESP32 | 1 | $8.000 | $8.000 | https://afel.cl/products/placa-de-desarrollo-esp32-38p |
| Sensor de distancia | HC-SR04 | 1 | $1.500 | $1.500 | https://afel.cl/products/sensor-de-ultrasonico-hc-sr04 |
| Mini impresora térmica (incluye 11 rollos de papel térmico) | iPrint SC03h (BLE) | 1 | $7.990 | $7.990 | https://www.mercadolibre.cl/mini-impresora-termica-portatil-bluetooth-gatito-11-rollos-color-rosa/p/MLC33293088#reviews|
| Tablet | iPad (Safari) | 1 | $0 | $0 | 
| Computador + parlantes | Python + YOLO | 1 | $0 | $0 |
| Proyector | Epson EB L210W | 1 | $0 | $0 | 
| **Total** | | | | **$17.490** | |

## Software

### Qué corre dónde

| Parte | Dónde corre | Lenguaje o herramienta | Archivo |
| :--- | :--- | :--- | :--- |
| Sensor de distancia | ESP32 | Arduino (C++) | [esp32_sensor_wifi.ino](./entregables/codigo/esp32_sensor_wifi/esp32_sensor_wifi.ino) |
| Detección, proyección, sonido e impresión | computador | Python | [FINAL.py](./entregables/codigo/FINAL.py) |
| Prueba de impresora | computador | Python | [probar_impresora_ble.py](./entregables/codigo/probar_impresora_ble.py) |
| Interfaz de dibujo | iPad (navegador) | HTML, CSS, JS (servida por Flask desde FINAL.py) | [FINAL.py](./entregables/codigo/FINAL.py) |

### Dependencias

| Librería o programa | Versión | Para qué se usa |
| --- | --- | --- |
| Python | 3.15 | lenguaje principal |
| OpenCV | 5.0.0.93 | lectura de video y dibujo de cajas y efectos |
| NumPy | 2.5.4 | operaciones sobre imágenes |
| Ultralytics YOLO | 8.4.208 | detección de palomas |
| Flask | 3.1.3 | servidor de la página de dibujo |
| pygame | 2.5.8 | sonido ambiente |
| Pillow | 13.0.0 | render de la boleta |
| bleak | 3.1.0 | impresión por Bluetooth (BLE) |
| Arduino IDE + soporte ESP32 | 2.3.10 | programar el sensor |

### Diagrama de flujo

```mermaid
flowchart TD
    A([Inicio]) --> B[Cargar video y detectar palomas con YOLO]
    B --> C[Reproducir video con sonido bajo]
    C --> D{¿Distancia menor o igual a 30 cm?}
    D -- No --> C
    D -- Sí --> E[Subir sonido y avanzar proyección]
    E --> F{¿La persona envía un dibujo?}
    F -- No --> D
    F -- Sí --> G[Proyectar dibujo sobre el video]
    G --> H[Convertir a boleta con fecha, hora y frase]
    H --> I[Imprimir por Bluetooth]
    I --> C
```

### Explicación del código

<!-- COMPLETAR: elegir 3 bloques de FINAL.py, no pegar el código completo -->

#### Bloque 1: Detección y seguimiento de palomas

```python
res = model.predict(frame, imgsz=IMGSZ_ANALISIS, conf=CONF_ANALISIS, iou=IOU_NMS,
                    classes=[CLASE_PALOMA] + list(CLASES_EXTRA), agnostic_nms=True, verbose=False)[0]
xyxy, confs = _filtrar_detecciones(res)
ids = seguidor.actualizar(xyxy, confs, M)
```

Cada cuadro del video pasa por YOLO, que devuelve las cajas donde cree ver un ave. Usamos una confianza baja para no perder palomas pequeñas o en vuelo, y `_filtrar_detecciones` descarta cajas imposiblemente grandes. Después un seguidor propio (`SeguidorAves`) asigna un número a cada paloma y lo mantiene entre cuadros, compensando el movimiento de la cámara. Así cada una conserva su "Paloma N" aunque se cruce con otra.

#### Bloque 2: Sensor de distancia

```python
def registrar_distancia_wifi(val):
    val = float(val)
    if val < 2.0:
        val = DISTANCIA_SIN_ECO_CM
    val = min(val, DISTANCIA_SIN_ECO_CM)
    recientes_wifi.append(val)
    with lock_sensores:
        distancia_actual = float(np.median(recientes_wifi))
```

El ESP32 mide la distancia con el HC-SR04 y la envía por Wi-Fi. El sensor entrega un 0 cuando no recibe eco, lo que significa que no hay nadie cerca, así que ese valor se convierte en "lejos". Además se promedian las últimas lecturas con la mediana, para que un dato falso no active ni apague la proyección por error. Cuando la distancia baja de 30 cm, el sistema inicia o avanza el video y sube el volumen.

#### Bloque 3: Boleta impresa

```python
zona_w, zona_h = w - 2 * m, h - m - alto_frase - y
esc = min(zona_w / float(dib.shape[1]), zona_h / float(dib.shape[0]))
im = cv2.resize(dib.astype(np.uint8) * 255, (nw, nh), interpolation=cv2.INTER_AREA)
pegar(im >= 110, m + (zona_w - nw) // 2, y + (zona_h - nh) // 2)
```

La boleta mide 3 × 5,7 cm. El código calcula el espacio que queda entre el título y la frase, reduce el dibujo para que quepa sin deformarse y lo centra. Después lo convierte a blanco y negro puro (`>= 110`), porque la impresora térmica solo imprime puntos negros. La fecha, el título y una frase elegida al azar se arman en la misma matriz de píxeles, y todo se envía por Bluetooth.

## Proceso

### Etapa inicial

Nuestra primera idea era traducir el comportamiento de las palomas a sonido. El algoritmo ya clasificaba dos estados, caminando y aleteando, y queríamos que cada uno sonara distinto: cuando una paloma aleteara, saldrían notas musicales, y entre todas formarían una "melodía" que cambiaba según lo que hacía la parvada.

Descartamos esa idea cuando incorporamos el dibujo del público. Con las cajas, el contador, el dibujo proyectado y las notas, había demasiado contenido visual y auditivo al mismo tiempo, y la persona no habría sabido a qué prestar atención. Preferimos dejar el sonido como una música ambiente que sube cuando alguien se acerca, y que el protagonismo lo tuviera el dibujo.

### Imágenes

|  |  |  |
| - | - | - |
| ![proceso](./imagenes/proceso01.jpg) | ![proceso](./imagenes/proceso02.jpg) | ![proceso](./imagenes/proceso03.jpg) |
| ![proceso](./imagenes/proceso04.jpg) | ![proceso](./imagenes/proceso05.jpg) | ![proceso](./imagenes/proceso06.jpg) |

## Resultado

Logramos una instalación que funciona de principio a fin. Un algoritmo detecta y numera a las palomas en el video, un sensor de distancia reconoce cuando una persona se acerca, la persona dibuja una paloma en el iPad y ese dibujo aparece sobre el video junto a las palomas reales. Al final, el dibujo se imprime como una boleta, con fecha, hora y una frase, que la persona se lleva.

Responde al problema porque obliga a detenerse a mirar a un animal que normalmente se ignora: para dibujar una paloma hay que observarla y recordarla. Y responde al concepto porque contrapone lo digital, la detección y clasificación del algoritmo, con lo análogo, el trazo propio de cada persona y el objeto impreso que se lleva consigo.

## Conclusiones

### Distancia entre premisa y resultado

Partimos pensando en que el algoritmo observara a las palomas y que su comportamiento, caminando o aleteando, se tradujera en sonido, con notas musicales que formaran una melodía. El resultado se parece a esa premisa en lo central: el sistema detecta, numera y clasifica a las palomas, y esa mirada del algoritmo sigue siendo el punto de partida de la instalación.

Se aleja en que la participación del público pasó a ser lo principal. Incorporamos el dibujo en el iPad, que se proyecta junto a las palomas reales, y la boleta impresa que la persona se lleva. El sonido dejó de expresar el comportamiento de las palomas y quedó como un ambiente que sube cuando alguien se acerca. Así, pasamos de una instalación donde el algoritmo era el protagonista a una donde el trazo de cada persona dialoga con él.

### Cosas no conseguidas

- **Traducir el comportamiento de las palomas en música.** Era nuestra idea inicial y la descartamos: sumada al dibujo, había demasiado contenido visual y auditivo al mismo tiempo.
- **Alternar varias plantillas de boleta.** Evaluamos tener distintos diseños que se fueran turnando, pero quedamos con una sola plantilla, con una frase distinta cada vez.
- **Una detección perfecta.** El algoritmo a veces confunde o pierde a una paloma cuando se cruzan o vuelan muy rápido, y su caja puede cambiar de forma. Mejoramos el seguimiento y estabilizamos las cajas, pero no logramos eliminar del todo esos errores.

### Descubrimientos al trabajar

- **Menos contenido comunica mejor.** Al sacar la música por estados y dejar el sonido como ambiente, el dibujo y las palomas se entendieron mejor.
- **Un sensor necesita filtrar sus datos.** Las lecturas de distancia a veces llegaban erróneas o en cero, y promediarlas con la mediana evitó activaciones por error.
- **La impresora térmica tiene sus límites.** Solo imprime puntos negros, así que el dibujo debe convertirse a blanco y negro, y la tipografía se ve bien solo en ciertos tamaños.
- **Probar con las personas.** Ver cómo se acercaban y dibujaban nos mostró cosas que no se notan al programar solas, como los tiempos de cada interacción.

## Uso de IA

| IA | Licencia | Problema a resolver | Qué usamos o descartamos |
| :--- | :--- | :--- | :--- |
| Claude (Anthropic) | Pro | Tracking de palomas con YOLO, implementación de página web y conexión a bluetooth de la impresora | **Usamos:** el seguimiento de palomas con YOLO, el servidor Flask con la página de dibujo, la conexión Bluetooth a la impresora y el sonido de fondo que sube con el sensor. Los fuimos ajustando probando el sistema, por ejemplo la forma de las cajas, el volumen y el diseño de la boleta.<br>**Descartamos:** el inicio con un pulso manual y la versión donde el público describía a las palomas con una palabra, porque el dibujo comunicaba mejor nuestro concepto. |

### Prompts utilizados

#### Prompt 1

> Necesito un programa en Python para una instalación interactiva. Debe reproducir videos de palomas en loop y usar YOLO para detectar y seguir a cada paloma, dibujando un recuadro celeste con el texto "Paloma N" y un contador total. Un sensor de distancia HC-SR04 conectado a un ESP32 envía la distancia por Wi-Fi: cuando alguien se acerca a 30 cm o menos, el video debe iniciarse o avanzar al siguiente. Un servidor Flask debe mostrar en un iPad una página donde la persona dibuja una paloma y la envía; ese dibujo debe aparecer sobre el video con tamaño y posición aleatorios y desaparecer a los 15 segundos. Además, debe reproducir un sonido de fondo en loop, con volumen bajo en reposo y alto cuando alguien se acerca. Por último, debe imprimir el dibujo por Bluetooth en una mini impresora térmica, como una boleta de 3 × 5,7 cm con título: "Mi paloma", fecha, hora y una frase.

### Código entregado por IA

- [FINAL.py](./entregables/codigo/FINAL.py): la IA escribió la estructura completa del programa:
  - `analizar_video` y `SeguidorAves`: detección y seguimiento de las palomas con YOLO, con el número de cada una ("Paloma N").
  - `hilo_lectura_esp32` y `registrar_distancia_wifi`: lectura de la distancia que envía el sensor.
  - `Audio`: sonido de fondo en bucle, con volumen bajo en reposo y alto cuando alguien se acerca.
  - `iniciar_servidor_flask` y `superponer_dibujos`: servidor que recibe el dibujo del iPad y lo proyecta sobre el video.
  - `efecto_vhs` y `mascara_pasto`: efectos visuales del video.
  - `_pagina_boleta` y `_enviar_a_impresora`: armado de la boleta y envío a la impresora por Bluetooth.

## Referentes y bibliografía

### Referentes

#### teamLab, The Way of Birds

teamLab. (s. f.). *The Way of Birds*. <https://www.teamlab.art/ew/asm-way-of-birds/>

<!-- COMPLETAR: qué tomamos y en qué nos diferenciamos -->

#### Beatriz da Costa, PigeonBlog

da Costa, B. (s. f.). *PigeonBlog*. ISEA. <https://isea-archives.siggraph.org/art-events/beatriz-da-costa-pigeonblog>

<!-- COMPLETAR: qué tomamos y en qué nos diferenciamos -->

### Bibliografía

- <!-- COMPLETAR: Apellido, N. (año). *Título*. Editorial. -->
