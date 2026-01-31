// ===== CNC SHIELD STEP KONTROL - ARDUINO 2 (D, E Eksenleri) =====
// İki Arduino sistemi - Bu Arduino D, E eksenlerini kontrol eder

#define D_STEP 2
#define E_STEP 3

#define D_DIR  5
#define E_DIR  6

#define ENABLE_PIN 8   // LOW = enable, HIGH = disable

// ===== EKSEN DEĞİŞKENLERİ =====
// Pin tanımları
const int stepPins[2] = {D_STEP, E_STEP};
const int dirPins[2] = {D_DIR, E_DIR};

// Eksen durumları
long targetSteps[2] = {0, 0};
long currentSteps[2] = {0, 0};
int delayUs[2] = {1000, 1000};  // Başlangıç hızı (µs)
bool running[2] = {false, false};

const int stepPulseUs = 10;  // STEP HIGH süresi
String cmdBuf = "";
char deviceID = '2';

// Zamanlama
unsigned long lastStepTime[2] = {0, 0};

void setup() {
  // Pin ayarları
  pinMode(D_STEP, OUTPUT); pinMode(D_DIR, OUTPUT);
  pinMode(E_STEP, OUTPUT); pinMode(E_DIR, OUTPUT);
  pinMode(ENABLE_PIN, OUTPUT);
  
  // Tüm çıkışları LOW yap
  digitalWrite(D_STEP, LOW); digitalWrite(D_DIR, LOW);
  digitalWrite(E_STEP, LOW); digitalWrite(E_DIR, LOW);
  digitalWrite(ENABLE_PIN, LOW);  // Motorları aktif et

  Serial.begin(115200);
  Serial.println("CNC_CTRL_V2_ARD2");
  Serial.println("Eksenler: D, E");
  printHelp();
  
  // Test: Başlangıçta LED yak-söndür
  for(int i = 0; i < 3; i++) {
    digitalWrite(LED_BUILTIN, HIGH);
    delay(100);
    digitalWrite(LED_BUILTIN, LOW);
    delay(100);
  }
}

void loop() {
  readSerialCommands();
  runMotors();
}

void printHelp() {
  Serial.println("--- KOMUTLAR ---");
  Serial.println("D+1000  -> D ekseninde 1000 step ileri");
  Serial.println("E-500   -> E ekseninde 500 step geri");
  Serial.println("VD1000  -> D hiz ayarla (us)");
  Serial.println("T       -> Test (100 step D)");
  Serial.println("?       -> Durum sorgula");
  Serial.println("!       -> Tum eksenleri durdur");
  Serial.println("R       -> Pozisyonlari sifirla");
  Serial.println("----------------");
}

void readSerialCommands() {
  while (Serial.available()) {
    char c = Serial.read();
    
    if (c == '\n' || c == '\r') {
      if (cmdBuf.length() > 0) {
        handleCommand(cmdBuf);
        cmdBuf = "";
      }
      continue;
    }
    
    if (c == ' ') continue;
    
    // Anlık komutlar
    if (c == '!') { stopAll(); continue; }
    if (c == '?') { sendStatus(); continue; }
    if (c == 'R' || c == 'r') { resetPositions(); continue; }
    if (c == 'T' || c == 't') { testMotor(); continue; }
    
    cmdBuf += c;
  }
}

// TEST MODU - D ekseninde 100 step at
void testMotor() {
  Serial.println("TEST BASLIYOR - D 100 step");
  
  digitalWrite(ENABLE_PIN, LOW);  // Enable
  delay(10);
  
  digitalWrite(D_DIR, HIGH);  // İleri yön
  delay(1);
  
  for (int i = 0; i < 100; i++) {
    digitalWrite(D_STEP, HIGH);
    delayMicroseconds(50);  // Uzun pulse
    digitalWrite(D_STEP, LOW);
    delayMicroseconds(2000);  // Yavaş hız
  }
  
  Serial.println("TEST BITTI");
}

void handleCommand(String s) {
  s.trim();
  s.toUpperCase();
  if (s.length() == 0) return;
  
  char first = s.charAt(0);
  
  // Hız ayarı: VD1000, VE1000
  if (first == 'V' && s.length() >= 3) {
    char axis = s.charAt(1);
    int idx = getAxisIndex(axis);
    if (idx >= 0) {
      int val = s.substring(2).toInt();
      if (val < 200) val = 200;
      if (val > 10000) val = 10000;
      delayUs[idx] = val;
      Serial.print("OK V"); Serial.print(axis); Serial.println(val);
    }
    return;
  }
  
  // Step komutu: D+1000, E-500
  int idx = getAxisIndex(first);
  if (idx >= 0 && s.length() >= 2) {
    char sign = s.charAt(1);
    long steps = s.substring(2).toInt();
    
    if (sign == '+' || sign == '-') {
      if (sign == '-') steps = -steps;
      targetSteps[idx] = currentSteps[idx] + steps;
      running[idx] = true;
      Serial.print("OK "); Serial.print(first);
      Serial.print(sign == '-' ? "" : "+"); Serial.println(steps);
    } else {
      steps = s.substring(1).toInt();
      if (steps != 0) {
        targetSteps[idx] = currentSteps[idx] + steps;
        running[idx] = true;
        Serial.print("OK "); Serial.print(first); Serial.println(steps);
      }
    }
    return;
  }
  
  Serial.print("ERR "); Serial.println(s);
}

int getAxisIndex(char axis) {
  if (axis == 'D') return 0;
  if (axis == 'E') return 1;
  return -1;
}

void runMotors() {
  unsigned long now = micros();
  
  for (int i = 0; i < 2; i++) {
    if (!running[i]) continue;
    
    // Zamanlama kontrolü
    if (now - lastStepTime[i] < (unsigned long)delayUs[i]) continue;
    lastStepTime[i] = now;
    
    long diff = targetSteps[i] - currentSteps[i];
    if (diff == 0) {
      running[i] = false;
      Serial.print("DONE "); Serial.println(getAxisChar(i));
      continue;
    }
    
    // Yön ayarla
    bool dir = (diff > 0);
    digitalWrite(dirPins[i], dir ? HIGH : LOW);
    
    // Step pulse gönder
    digitalWrite(stepPins[i], HIGH);
    delayMicroseconds(stepPulseUs);
    digitalWrite(stepPins[i], LOW);
    
    // Pozisyon güncelle
    currentSteps[i] += (dir ? 1 : -1);
  }
}

char getAxisChar(int idx) {
  if (idx == 0) return 'D';
  if (idx == 1) return 'E';
  return '?';
}

void stopAll() {
  for (int i = 0; i < 2; i++) {
    running[i] = false;
    targetSteps[i] = currentSteps[i];
  }
  Serial.println("STOPPED");
}

void resetPositions() {
  for (int i = 0; i < 2; i++) {
    currentSteps[i] = 0;
    targetSteps[i] = 0;
    running[i] = false;
  }
  Serial.println("RESET");
}

void sendStatus() {
  Serial.print("STATUS ");
  Serial.print(deviceID);
  Serial.print(" D:"); Serial.print(currentSteps[0]);
  Serial.print("/"); Serial.print(running[0] ? "R" : "S");
  Serial.print(" E:"); Serial.print(currentSteps[1]);
  Serial.print("/"); Serial.println(running[1] ? "R" : "S");
}
