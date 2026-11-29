# parvada-en-codigo

Instalación interactiva donde un algoritmo detecta y clasifica palomas en video, y la persona responde dibujando una paloma a mano que se proyecta junto a ellas y se lleva impresa en una boleta.

![proyecto](./imagenes/proyecto.png)

## Acerca del proyecto

- **Grupo 06** 
- Curso: Taller 4: Problema y concepto, DIS09221_C07, 2026-2
- Docentes: Carolina Pino y Felipe Roa
- Ayudante: Santiago Gaete
- Tema asignado: Mascotas, simulación y apariencia
- Lugar asignado: <!-- COMPLETAR -->

### Integrantes

| Nombre | GitHub | Rol |
| :--- | :--- | :--- |
| Florencia Alvarado | [usuario-github](https://github.com/usuario-github) | investigación y prototipo |
| Fernanda Aceituno | [usuario-github](https://github.com/usuario-github) | prototipo |
| Rocío Díaz | [usuario-github](https://github.com/usuario-github) | código y electrónica |
| Catalina Toledo | [usuario-github](https://github.com/usuario-github) | código y prototipo |

### Entregables

- [Video](https://youtube.com/) <!-- COMPLETAR enlace -->
- [Ficha tabloide](./entregables/ficha-tabloide.pdf) <!-- COMPLETAR: subir el PDF -->
- [Código](./entregables/codigo/)

## Concepto

**Concepto aplicado**: el diálogo entre lo análogo y lo digital. Mientras el algoritmo observa y clasifica, el trazo hecho a mano devuelve la huella humana como protagonista.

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

<!-- COMPLETAR: qué nos motivó y por qué es relevante -->

### Persona Usuaria Objetivo

Público general, que se detiene a mirar y es invitado a participar. La interacción es breve, intuitiva y deja un objeto: la boleta.

## Contexto y problema

### Trabajo de campo

Nos tocó Plaza de Armas. Fuimos el 23 de Octubre, solo a observar. Lo que más encontramos fueron palomas: eran la mayoría de los animales presentes, y se adueñaban del lugar. Se adaptan a las personas o, más bien, nosotras nos adaptamos a ellas: tratando de evitarlas, esquivando su aleteo y observando cómo se paraban en las ramas de los árboles.

Lo que nos interesó fue su comportamiento y, sobre todo cómo nos comportábamos nosotras a su alrededor. Además, notamos que mucha gente las ve como un estorbo: son un animal de cierta forma abandonado por la persona común, sin un objetivo claro como cuando eran mensajeras de guerra. Por eso decidimos hacerlas el centro de nuestro proyecto.

![trabajo de campo](./imagenes/campo.jpg)

### Problema u oportunidad

La oportunidad está en volver a hacerlas visibles, poniendo frente a frente la mirada del algoritmo, que las detecta y clasifica, y la de una persona, que las dibuja.

### Objetivos

1. Hacer visibles a las palomas, un animal cotidiano que las personas suelen ignorar, invitando al público a detenerse a observarlas.
2. Contraponer la mirada del algoritmo, que detecta y clasifica, con la de la persona, que dibuja y recuerda.
3. Devolver un objeto físico, la boleta, que traslade la experiencia digital a algo que se pueda guardar.

### Objetivos de Desarrollo Sostenible

- **[ODS 9: Industria, Innovación e Infraestructura](https://www.un.org/sustainabledevelopment/es/sustainable-development-goals/)**. 

## Sistema

### Esquema general

![esquema general](./imagenes/esquema-general.png)

### Esquema electrónico

<!-- COMPLETAR: esquema del ESP32 + HC-SR04 -->

![esquema electrónico](./imagenes/esquema-electronico.png)

### Bill of materials

| Componente | Valor o modelo | Cantidad | Precio unitario | Subtotal | Link de compra |
| :--- | :--- | :---: | ---: | ---: | :--- |
| Microcontrolador | ESP32 | 1 | $8.000 | $8.000 | https://afel.cl/products/placa-de-desarrollo-esp32-38p?variant=45125280596120&country=CL&currency=CLP&utm_medium=product_sync&utm_source=google&utm_content=sag_organic&utm_campaign=sag_organic&srsltid=AYCX9vKDqjuxdvilkX8DVYG1JGof4DOt8Uwpz6Xfcrn9i24dXHitM3JRQAg |
| Sensor de distancia | HC-SR04 | 1 | $1.500 | $1.500 | https://afel.cl/products/sensor-de-ultrasonico-hc-sr04?variant=45125226365080&country=CL&currency=CLP&utm_medium=product_sync&utm_source=google&utm_content=sag_organic&utm_campaign=sag_organic&utm_term=&utm_campaign=@+Smart+Shopping+2&utm_source=adwords&utm_medium=ppc&hsa_acc=1808722794&hsa_cam=19569174895&hsa_grp=&hsa_ad=&hsa_src=x&hsa_tgt=&hsa_kw=&hsa_mt=&hsa_net=adwords&hsa_ver=3&gad_source=1&gad_campaignid=19560974580&gbraid=0AAAAADBMsFSTiJr2irVgoX-GhlgasPFFM&gclid=CjwKCAiAt6_YBhA7EiwAeGntHENBIWh9TJ1ItK8v2PppRnjxUZLx_xEFEEbgKBoL8PqJLvoePbXX-xoClZ0QAvD_BwE |
| Mini impresora térmica (incluye 11 rollos de papel térmico) | iPrint SC03h (BLE) | 1 | $7.990 | $7.990 | https://www.mercadolibre.cl/mini-impresora-termica-portatil-bluetooth-gatito-11-rollos-color-rosa/p/MLC33293088#reviews|
| Tablet | iPad (Safari) | 1 | $0 | $0 | 
| Computador | Python + YOLO | 1 | $0 | $0 |
| Proyector | modelo | 1 | $0 | $0 | 
| Parlantes | modelo | 1 | $0 | $0 | 
| **Total** | | | | **$17.490** | |

## Software

### Qué corre dónde

| Parte | Dónde corre | Lenguaje o herramienta | Archivo |
| :--- | :--- | :--- | :--- |
| Sensor de distancia | ESP32 | Arduino (C++) | [esp32_sensor_wifi.ino](./entregables/codigo/esp32_sensor_wifi/esp32_sensor_wifi.ino) |
| Detección, proyección, sonido e impresión | computador | Python | [main.py](./entregables/codigo/main.py) |
| Prueba de impresora | computador | Python | [probar_impresora_ble.py](./entregables/codigo/probar_impresora_ble.py) |
| Interfaz de dibujo | iPad (navegador) | HTML, CSS, JS (servida por Flask desde main.py) | [main.py](./entregables/codigo/main.py) |

### Dependencias

| Librería o programa | Versión | Para qué se usa |
| --- | --- | --- |
| Python | <!-- COMPLETAR --> | lenguaje principal |
| OpenCV (`opencv-python`) | <!-- COMPLETAR --> | lectura de video y dibujo de cajas y efectos |
| NumPy | <!-- COMPLETAR --> | operaciones sobre imágenes |
| Ultralytics YOLO | <!-- COMPLETAR --> | detección de palomas |
| Flask | <!-- COMPLETAR --> | servidor de la página de dibujo |
| pygame | <!-- COMPLETAR --> | sonido ambiente |
| Pillow | <!-- COMPLETAR --> | render de la boleta |
| bleak | <!-- COMPLETAR --> | impresión por Bluetooth (BLE) |
| Arduino IDE + soporte ESP32 | <!-- COMPLETAR --> | programar el sensor |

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

<!-- COMPLETAR: elegir 3 bloques de main.py, no pegar el código completo -->

#### Bloque 1

```python
# fragmento de código
```

Qué hace y por qué está hecho así.

#### Bloque 2

```python
# fragmento de código
```

Qué hace y por qué está hecho así.

#### Bloque 3

```python
# fragmento de código
```

Qué hace y por qué está hecho así.

## Proceso

### Etapa inicial

<!-- COMPLETAR: primeras ideas, lo que se descartó y por qué -->

### Imágenes

|  |  |  |
| - | - | - |
| ![proceso](./imagenes/proceso00.jpg) | ![proceso](./imagenes/proceso01.jpg) | ![proceso](./imagenes/proceso02.jpg) |
| ![proceso](./imagenes/proceso03.jpg) | ![proceso](./imagenes/proceso04.jpg) | ![proceso](./imagenes/proceso05.jpg) |

## Resultado

<!-- COMPLETAR: qué logramos y cómo responde al problema y al concepto -->

| | |
| - | - |
| ![vista general](./imagenes/resultado00.png) | ![detalle](./imagenes/boleta-ejemplo.png) |
| ![en uso](./imagenes/resultado02.jpg) | ![montaje](./imagenes/resultado03.jpg) |

## Conclusiones

### Distancia entre premisa y resultado

<!-- COMPLETAR -->

### Cosas no conseguidas

<!-- COMPLETAR -->

### Descubrimientos al trabajar

<!-- COMPLETAR -->

## Uso de IA

| IA | Licencia | Problema a resolver | Qué usamos o descartamos |
| :--- | :--- | :--- | :--- |
| Claude (Anthropic) | <!-- COMPLETAR: gratuita / pagada --> | <!-- COMPLETAR --> | <!-- COMPLETAR --> |

### Prompts utilizados

#### Prompt 1

> <!-- COMPLETAR -->

### Código entregado por IA

- [main.py](./entregables/codigo/main.py): <!-- COMPLETAR: qué funciones entregó la IA y qué les modificamos -->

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
