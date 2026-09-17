// Upload to an Arduino-compatible board; open its port at 115200 baud.
// Synthetic sample data, not a real sensor reading.
void setup() {
  Serial.begin(115200);
}

void loop() {
  float phase = millis() / 2000.0;
  Serial.print("temperatura=");
  Serial.println(25.0 + 2.0 * sin(phase));
  Serial.print("tensao=");
  Serial.println(3.3 + 0.08 * cos(phase));
  delay(200);
}
