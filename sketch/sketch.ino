// Interactive Christmas Tree — 15 Modulino LED Matrix, a Modulino Buzzer and a
// Modulino Buttons on the Qwiic bus.
//
// Python draws the animations and sends finished frames; the sketch puts them on
// the matrices, plays the carols with exact timing and reports the buttons.
// All Bridge handlers are registered with provide_safe, so they run on the main
// thread between loop() calls: only one thread ever touches the I2C bus.

#include <Arduino_RouterBridge.h>
#include <Arduino_Modulino.h>
#include <Arduino_LED_Matrix.h>

// First byte every Modulino answers with, whatever its I2C address
#define BUZZER_PINSTRAP 0x3C
#define BUTTONS_PINSTRAP 0x7C
#define MATRIX_PINSTRAP 0x72

#define MONO_BYTES 12   // one byte per column, bit 0 = top
#define GRAY_BYTES 48
#define RECORD_CHARS (2 + MONO_BYTES * 2)  // address + frame, in hex
#define MAX_NOTES 400
#define REPEAT_GAP_MS 35  // between two equal notes, so they are heard apart
#define OVERLAP_MS 80     // a note rings until the next one replaces it
#define REFRESH_MS 15      // how often the sounding note is sent again
#define BUS_QUIET_US 400  // free bus before and after a message to the buzzer
#define BUTTON_POLL_MS 25
#define LONG_PRESS_MS 700

static ArduinoLEDMatrix onboard;
static uint8_t buzzerAddr = 0;
static uint8_t buttonsAddr = 0;

static uint16_t noteFreq[MAX_NOTES];
static uint16_t noteMs[MAX_NOTES];
static int noteCount = 0;
static int notePos = -1;  // -1 = no song playing
static unsigned long nextNoteAt = 0;
static uint16_t soundFreq = 0;         // the note sounding now
static unsigned long soundSent = 0;    // last time it was sent
static unsigned long soundEnd = 0;
static int lostNotes = 0;          // notes the buzzer did not take
static unsigned long maxLate = 0;  // worst delay of a note, in ms

static bool pressed[3] = {false, false, false};
static bool longSent[3] = {false, false, false};
static unsigned long pressedAt[3] = {0, 0, 0};
static unsigned long lastPoll = 0;

static const uint8_t TREE_FRAME[104] = {
  0,0,0,0,0,0,7,0,0,0,0,0,0,
  0,0,0,0,0,7,7,7,0,0,0,0,0,
  0,0,0,0,0,3,7,3,0,0,0,0,0,
  0,0,0,0,3,7,3,3,3,0,0,0,0,
  0,0,0,3,3,3,3,7,3,3,0,0,0,
  0,0,3,3,7,3,3,3,3,7,3,0,0,
  0,3,3,3,3,3,7,3,3,3,3,3,0,
  0,0,0,0,0,0,7,0,0,0,0,0,0,
};

static bool answers(uint8_t addr) {
  auto* wire = Module::getWire();
  wire->beginTransmission(addr);
  return wire->endTransmission() == 0;
}

static bool sendBytes(uint8_t addr, const uint8_t* data, size_t len) {
  auto* wire = Module::getWire();
  wire->beginTransmission(addr);
  wire->write(data, len);
  return wire->endTransmission() == 0;
}

// Pinstrap byte followed by three bytes that depend on the Modulino type
static bool readStatus(uint8_t addr, uint8_t* buf) {
  auto* wire = Module::getWire();
  for (int attempt = 0; attempt < 3; attempt++) {
    if (attempt) delay(2);
    if (wire->requestFrom(addr, (uint8_t)4) != 4) continue;
    for (int i = 0; i < 4; i++) buf[i] = wire->read();
    if (buf[0] != 0xFF) return true;  // 0xFF = the module was busy
  }
  return false;
}

// The matrix firmware reads exactly 12 bytes in mono mode and 48 in grayscale,
// so commands must be padded to the length it is waiting for.
static bool sendMatrixCommand(uint8_t addr, bool gray, uint8_t a, uint8_t b, uint8_t c) {
  uint8_t data[GRAY_BYTES] = {a, b, c};
  return sendBytes(addr, data, gray ? GRAY_BYTES : MONO_BYTES);
}

// True if a matrix answers at addr; leaves it in mono mode
static bool prepareMatrix(uint8_t addr) {
  uint8_t s[4];
  if (!answers(addr) || !readStatus(addr, s) || s[0] != MATRIX_PINSTRAP) return false;
  if (s[1] == 'G') {
    sendMatrixCommand(addr, true, 'M', 'O', 'N');
    delay(2);
  }
  return true;
}

// The firmware takes a frame that begins with one of these letters as a command:
// "CF" rewrites the I2C address and "DIE" jumps to the bootloader. Drop one pixel
// from any drawing that happens to match.
static void defuse(uint8_t* f) {
  bool command = (f[0] == 'C' && f[1] == 'F') || (f[0] == 'D' && f[1] == 'I' && f[2] == 'E')
              || (f[0] == 'M' && f[1] == 'O' && f[2] == 'N') || (f[0] == 'G' && f[1] == 'S' && f[2] == '4');
  if (command) f[1] &= f[1] - 1;
}

static int hexByte(const String& s, int i) {
  auto digit = [](char c) { return c <= '9' ? c - '0' : (c | 32) - 'a' + 10; };
  return digit(s[i]) << 4 | digit(s[i + 1]);
}

static void silence() {
  uint8_t off[8] = {0};
  if (buzzerAddr) sendBytes(buzzerAddr, off, sizeof(off));
}

static void beep(uint32_t freq, uint32_t ms) {
  uint8_t data[8];
  memcpy(data, &freq, 4);
  memcpy(data + 4, &ms, 4);
  if (!buzzerAddr) return;
  delayMicroseconds(BUS_QUIET_US);
  bool sent = false;
  for (int attempt = 0; attempt < 4 && !sent; attempt++) {
    if (attempt) delay(1);
    sent = sendBytes(buzzerAddr, data, sizeof(data));
  }
  if (!sent) lostNotes++;
  delayMicroseconds(BUS_QUIET_US);
}

// Starts the next note when it is time, and keeps sending the one that sounds.
// While the matrices are being drawn the buzzer sometimes goes quiet in the middle
// of a note; sending the note again makes it sound at once, and changes nothing if
// it was sounding. Called between matrices too, so drawing never holds up the music.
static void playNotes() {
  if (notePos < 0) return;
  unsigned long now = millis();

  if (notePos < noteCount && (long)(now - nextNoteAt) >= 0) {
    maxLate = max(maxLate, now - nextNoteAt);
    uint32_t ms = noteMs[notePos];
    uint16_t next = notePos + 1 < noteCount ? noteFreq[notePos + 1] : 0;
    soundFreq = noteFreq[notePos];
    uint32_t length = next == 0 ? ms : next == soundFreq ? ms - min((uint32_t)REPEAT_GAP_MS, ms / 4) : ms + OVERLAP_MS;
    soundSent = now;
    soundEnd = nextNoteAt + length;
    nextNoteAt += ms;  // from the planned time, so delays never add up
    notePos++;
    if (soundFreq && (long)(soundEnd - now) > 0) beep(soundFreq, soundEnd - now);
    return;
  }

  if (!soundFreq || now - soundSent < REFRESH_MS || (long)(soundEnd - now) < 5) return;
  soundSent = now;
  beep(soundFreq, soundEnd - now);
}

// Finds every Modulino on the bus. Returns "address:pinstrap,..." in decimal;
// pinstrap 0 = something answered but did not say what it is.
String scan() {
  String out = "";
  for (uint8_t addr = 0x08; addr < 0x78; addr++) {
    uint8_t s[4] = {0};
    if (!answers(addr)) continue;
    if (!readStatus(addr, s)) s[0] = 0;
    if (s[0] == MATRIX_PINSTRAP) prepareMatrix(addr);
    if (s[0] == BUZZER_PINSTRAP) buzzerAddr = addr;
    if (s[0] == BUTTONS_PINSTRAP) buttonsAddr = addr;
    if (out.length()) out += ",";
    out += String(addr) + ":" + String(s[0]);
  }
  return out;
}

// Frames for up to 8 matrices, 26 hex characters each: address, then 12 columns.
// Returns a bit mask of the records whose matrix did not answer.
int frame(String data) {
  int missing = 0;
  for (int n = 0; (n + 1) * RECORD_CHARS <= (int)data.length(); n++) {
    int at = n * RECORD_CHARS;
    playNotes();
    uint8_t cols[MONO_BYTES];
    for (int i = 0; i < MONO_BYTES; i++) cols[i] = hexByte(data, at + 2 + i * 2);
    defuse(cols);
    if (!sendBytes(hexByte(data, at), cols, MONO_BYTES)) missing |= 1 << n;
  }
  return missing;
}

// 0 = ok, 1 = no matrix at cur, 2 = new address in use, 3 = no answer at the new
// address, 4 = address out of range. Stored in the module's flash.
int set_address(int cur, int next) {
  if (next < 0x08 || next > 0x77) return 4;
  if (cur < 0x08 || cur > 0x77 || !prepareMatrix(cur)) return 1;
  if (cur == next) return 0;
  if (answers(next)) return 2;
  sendMatrixCommand(cur, false, 'C', 'F', next * 2);
  // The module saves the address and restarts itself
  for (int i = 0; i < 20; i++) {
    delay(50);
    if (prepareMatrix(next)) return 0;
  }
  return 3;
}

// Adds notes to the song: "freq,ms,freq,ms,...", freq 0 = rest
int song_load(bool first, String notes) {
  if (first) {
    notePos = -1;
    noteCount = 0;
  }
  int at = 0;
  int len = notes.length();
  while (at < len && noteCount < MAX_NOTES) {
    int comma = notes.indexOf(',', at);
    if (comma < 0) break;
    int end = notes.indexOf(',', comma + 1);
    if (end < 0) end = len;
    noteFreq[noteCount] = notes.substring(at, comma).toInt();
    noteMs[noteCount] = notes.substring(comma + 1, end).toInt();
    noteCount++;
    at = end + 1;
  }
  return noteCount;
}

bool song_play() {
  if (!buzzerAddr || noteCount == 0) return false;
  notePos = 0;
  soundFreq = 0;
  lostNotes = 0;
  maxLate = 0;
  nextNoteAt = millis();
  return true;
}

bool song_stop() {
  notePos = -1;
  soundFreq = 0;
  silence();
  return true;
}

// The LEDs next to buttons A, B and C
bool button_leds(bool a, bool b, bool c) {
  uint8_t data[3] = {a, b, c};
  return buttonsAddr && sendBytes(buttonsAddr, data, sizeof(data));
}

static void playSong() {
  playNotes();
  if (notePos < noteCount || notePos < 0 || (long)(millis() - nextNoteAt) < 0) return;
  notePos = -1;
  soundFreq = 0;
  silence();
  Bridge.notify("song_done", lostNotes, (int)maxLate);
}

static void pollButtons() {
  if (!buttonsAddr || millis() - lastPoll < BUTTON_POLL_MS) return;
  lastPoll = millis();
  uint8_t s[4];
  if (!readStatus(buttonsAddr, s) || s[0] != BUTTONS_PINSTRAP) return;
  for (int i = 0; i < 3; i++) {
    bool down = s[i + 1] != 0;
    if (down && !pressed[i]) {
      pressedAt[i] = millis();
      longSent[i] = false;
    } else if (down && !longSent[i] && millis() - pressedAt[i] >= LONG_PRESS_MS) {
      longSent[i] = true;
      Bridge.notify("button", i, 1);
    } else if (!down && pressed[i] && !longSent[i]) {
      Bridge.notify("button", i, 0);
    }
    pressed[i] = down;
  }
}

void setup() {
  onboard.begin();
  onboard.setGrayscaleBits(3);
  onboard.draw(TREE_FRAME);

  Bridge.begin();
  Modulino.begin();
  scan();

  Bridge.provide_safe("scan", scan);
  Bridge.provide_safe("frame", frame);
  Bridge.provide_safe("set_address", set_address);
  Bridge.provide_safe("song_load", song_load);
  Bridge.provide_safe("song_play", song_play);
  Bridge.provide_safe("song_stop", song_stop);
  Bridge.provide_safe("button_leds", button_leds);
}

void loop() {
  playSong();
  pollButtons();
  delay(1);
}
