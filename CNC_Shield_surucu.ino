// ===== CNC SHIELD STEP KONTROL - ARDUINO 1 (X, Y, Z Eksenleri) =====
// İki Arduino sistemi - Bu Arduino X, Y, Z eksenlerini kontrol eder

#define X_STEP 2
#define Y_STEP 3
#define Z_STEP 4

#define X_DIR  5
#define Y_DIR  6
#define Z_DIR  7

#define ENABLE_PIN 8   // LOW = enable, HIGH = disable

// ===== EKSEN DEĞİŞKENLERİ =====
// Pin tanımları
const int stepPins[3] = {X_STEP, Y_STEP, Z_STEP};
const int dirPins[3] = {X_DIR, Y_DIR, Z_DIR};

// Eksen durumları
long targetSteps[3] = {0, 0, 0};
long currentSteps[3] = {0, 0, 0};
int delayUs[3] = {1000, 1000, 1000};  // Başlangıç hızı (µs) - daha yavaş başla
bool running[3] = {false, false, false};

const int stepPulseUs = 10;  // STEP HIGH süresi (artırıldı)
String cmdBuf = "";
char deviceID = '1';

// Zamanlama
unsigned long lastStepTime[3] = {0, 0, 0};

void setup() {
  // Pin ayarları
  pinMode(X_STEP, OUTPUT); pinMode(X_DIR, OUTPUT);
  pinMode(Y_STEP, OUTPUT); pinMode(Y_DIR, OUTPUT);
  pinMode(Z_STEP, OUTPUT); pinMode(Z_DIR, OUTPUT);
  pinMode(ENABLE_PIN, OUTPUT);
  
  // Tüm çıkışları LOW yap
  digitalWrite(X_STEP, LOW); digitalWrite(X_DIR, LOW);
  digitalWrite(Y_STEP, LOW); digitalWrite(Y_DIR, LOW);
  digitalWrite(Z_STEP, LOW); digitalWrite(Z_DIR, LOW);
  digitalWrite(ENABLE_PIN, LOW);  // Motorları aktif et

  Serial.begin(115200);
  Serial.println("CNC_CTRL_V2_ARD1");
  Serial.println("Eksenler: X, Y, Z");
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
  Serial.println("X+1000  -> X ekseninde 1000 step ileri");
  Serial.println("Y-500   -> Y ekseninde 500 step geri");
  Serial.println("VX1000  -> X hiz ayarla (us)");
  Serial.println("T       -> Test (100 step X)");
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

// TEST MODU - X ekseninde 100 step at
void testMotor() {
  Serial.println("TEST BASLIYOR - X 100 step");
  
  digitalWrite(ENABLE_PIN, LOW);  // Enable
  delay(10);
  
  digitalWrite(X_DIR, HIGH);  // İleri yön
  delay(1);
  
  for (int i = 0; i < 100; i++) {
    digitalWrite(X_STEP, HIGH);
    delayMicroseconds(50);  // Uzun pulse
    digitalWrite(X_STEP, LOW);
    delayMicroseconds(2000);  // Yavaş hız
  }
  
  Serial.println("TEST BITTI");
}

void handleCommand(String s) {
  s.trim();
  s.toUpperCase();
  if (s.length() == 0) return;
  
  char first = s.charAt(0);
  
  // Hız ayarı: VX1000, VY1000, VZ1000
  if (first == 'V' && s.length() >= 3) {
    char axis = s.charAt(1);
    int idx = getAxisIndex(axis);
    if (idx >= 0) {
      int val = s.substring(2).toInt();
      if (val < 200) val = 200;    // Minimum 200µs
      if (val > 10000) val = 10000; // Maximum 10000µs
      delayUs[idx] = val;
      Serial.print("OK V"); Serial.print(axis); Serial.println(val);
    }
    return;
  }
  
  // Step komutu: X+1000, Y-500, Z+200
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
      // Direkt sayı: X1000 = X+1000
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
  if (axis == 'X') return 0;
  if (axis == 'Y') return 1;
  if (axis == 'Z') return 2;
  return -1;
}

void runMotors() {
  unsigned long now = micros();
  
  for (int i = 0; i < 3; i++) {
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
  if (idx == 0) return 'X';
  if (idx == 1) return 'Y';
  if (idx == 2) return 'Z';
  return '?';
}

void stopAll() {
  for (int i = 0; i < 3; i++) {
    running[i] = false;
    targetSteps[i] = currentSteps[i];
  }
  Serial.println("STOPPED");
}

void resetPositions() {
  for (int i = 0; i < 3; i++) {
    currentSteps[i] = 0;
    targetSteps[i] = 0;
    running[i] = false;
  }
  Serial.println("RESET");
}

void sendStatus() {
  Serial.print("STATUS ");
  Serial.print(deviceID);
  Serial.print(" X:"); Serial.print(currentSteps[0]);
  Serial.print("/"); Serial.print(running[0] ? "R" : "S");
  Serial.print(" Y:"); Serial.print(currentSteps[1]);
  Serial.print("/"); Serial.print(running[1] ? "R" : "S");
  Serial.print(" Z:"); Serial.print(currentSteps[2]);
  Serial.print("/"); Serial.println(running[2] ? "R" : "S");
}
