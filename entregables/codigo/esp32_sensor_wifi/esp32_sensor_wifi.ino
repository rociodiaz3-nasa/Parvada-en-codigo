/*
  ESP32 + sensor ultrasonico (HC-SR04): envia la distancia por Wi-Fi al computador.
  No necesita cable USB al computador: alimentalo con un power bank o un cargador de celular.

  1) Cambia WIFI_NOMBRE, WIFI_CLAVE e IP_COMPUTADOR (la IP que el programa muestra al iniciar:
     "Sensor por Wi-Fi: el ESP32 debe enviar a http://192.168.X.X:5000/distancia?cm=NUMERO").
  2) Computador, iPad y ESP32 deben estar en la MISMA red Wi-Fi (2.4 GHz: el ESP32 no usa 5 GHz).
  3) Deja la IP del computador fija (reserva de IP en el router), si no el ESP32 deja de encontrarlo.

  Conexion (la del proyecto): TRIG -> GPIO 5 | ECHO -> GPIO 18 | VCC -> 5V (VIN) | GND -> GND
  ATENCION: el pin ECHO del HC-SR04 entrega 5 V y el ESP32 tolera 3,3 V. Pon un divisor de voltaje en ECHO
  (resistencias 1 kΩ en serie + 2 kΩ a GND) o usa un sensor de 3,3 V (HC-SR04P / JSN-SR04T 3.3V).
*/
#include <WiFi.h>
#include <HTTPClient.h>

const char* WIFI_NOMBRE   = "NOMBRE_DE_TU_WIFI";
const char* WIFI_CLAVE    = "CLAVE_DE_TU_WIFI";
const char* IP_COMPUTADOR = "192.168.1.50";   // la IP que muestra el programa del computador
const int   PUERTO        = 5000;

const int PIN_TRIG = 5;
const int PIN_ECHO = 18;
const int INTERVALO_MS = 100;                 // 10 lecturas por segundo

HTTPClient http;
String url;
unsigned long ultimo = 0;

float medirCm() {
  digitalWrite(PIN_TRIG, LOW);  delayMicroseconds(2);
  digitalWrite(PIN_TRIG, HIGH); delayMicroseconds(10);
  digitalWrite(PIN_TRIG, LOW);
  unsigned long dur = pulseIn(PIN_ECHO, HIGH, 30000);   // maximo ~5 m
  if (dur == 0) return 0;                               // 0 = sin eco (el programa lo toma como "lejos")
  return dur * 0.0343f / 2.0f;
}

void conectarWiFi() {
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_NOMBRE, WIFI_CLAVE);
  Serial.print("Conectando a Wi-Fi");
  unsigned long t0 = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - t0 < 20000) { delay(300); Serial.print("."); }
  if (WiFi.status() == WL_CONNECTED) {
    Serial.print("\nConectado. IP del ESP32: "); Serial.println(WiFi.localIP());
  } else {
    Serial.println("\nNo se pudo conectar; reintento...");
  }
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_TRIG, OUTPUT);
  pinMode(PIN_ECHO, INPUT);
  conectarWiFi();
  http.setReuse(true);                    // mantiene la conexion abierta: respuesta mas rapida
  http.setTimeout(800);
}

void loop() {
  if (WiFi.status() != WL_CONNECTED) { conectarWiFi(); return; }
  if (millis() - ultimo < INTERVALO_MS) return;
  ultimo = millis();

  float cm = medirCm();
  url = String("http://") + IP_COMPUTADOR + ":" + PUERTO + "/distancia?cm=" + String(cm, 1);
  http.begin(url);
  int codigo = http.GET();
  http.end();
  Serial.printf("%.1f cm -> %s (%d)\n", cm, codigo == 200 ? "enviado" : "ERROR", codigo);
}
