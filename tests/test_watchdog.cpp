// The watchdog's rules, simulated second by second.
#include "../components/e72_watchdog/e72_watchdog.h"

#include <cstdio>
#include <cstdlib>
#include <functional>
#include <vector>

#define CHECK(condition) \
  do { \
    if (!(condition)) { \
      std::printf("%s:%d: failed: %s\n", __FILE__, __LINE__, #condition); \
      std::exit(1); \
    } \
  } while (0)

constexpr int HOUR = 3600;
constexpr int DAY = 24 * HOUR;

struct Simulation {
  uint32_t start;  // millis() at second 0
  E72Watchdog watchdog{};
  uint32_t sent{0};
  uint32_t received{0};
  bool enabled{true};
  std::vector<int> resets{};  // the second of each reset

  // step(second) changes the counters before each check.
  void run(int from, int to, const std::function<void(int)> &step) {
    for (int second = from; second < to; second++) {
      step(second);
      if (this->watchdog.check(this->start + second * 1000u, this->sent, this->received, this->enabled))
        this->resets.push_back(second);
    }
  }
};

void quiet_when_healthy(uint32_t start) {
  Simulation idle{start};
  idle.run(0, DAY, [](int) {});
  CHECK(idle.resets.empty());

  Simulation answering{start};
  answering.run(0, DAY, [&](int second) {
    if (second % 7 == 0)
      answering.sent += 20;
    if (second % 7 == 1)
      answering.received += 20;
  });
  CHECK(answering.resets.empty());

  Simulation one_lost_reply{start};
  one_lost_reply.run(0, DAY, [&](int second) {
    if (second == 100)
      one_lost_reply.sent += 20;
  });
  CHECK(one_lost_reply.resets.empty());
}

void recovers_a_hang(uint32_t start) {
  Simulation s{start};
  // Healthy for 100 s, then silent until a reset. The border router retries every 40 s.
  s.run(0, HOUR, [&](int second) {
    const bool hung = second >= 100 && s.resets.empty();
    if (second < 100 ? second % 5 == 0 : second % 40 == 0) {
      s.sent += 20;
      if (!hung)
        s.received += 20;
    }
  });
  CHECK(s.resets.size() == 1);
  CHECK(s.resets[0] <= 200);
  CHECK(!s.watchdog.silent);
  CHECK(s.watchdog.resets == 1);
}

void backs_off_when_resets_dont_help(uint32_t start) {
  Simulation s{start};
  s.run(0, HOUR, [&](int second) {
    if (second % 40 < 9)
      s.sent += 8;
  });
  CHECK(s.watchdog.silent);
  CHECK(s.resets.size() >= 6 && s.resets.size() <= 9);
  for (size_t i = 1; i < s.resets.size(); i++)
    CHECK(s.resets[i] - s.resets[i - 1] >= (i < 3 ? 60 : 600));

  // Once it has answered again, the next hang is handled quickly.
  const size_t before = s.resets.size();
  s.run(HOUR, HOUR + 100, [&](int) { s.sent++, s.received++; });
  CHECK(!s.watchdog.silent);
  s.run(HOUR + 100, HOUR + 300, [&](int second) {
    if (second % 40 == 0)
      s.sent += 8;
  });
  CHECK(s.resets.size() > before);
  CHECK(s.resets[before] <= HOUR + 190);
}

void stays_off_when_disabled(uint32_t start) {
  Simulation s{start};
  s.enabled = false;  // switched off, or at 115200
  s.run(0, HOUR, [&](int) { s.sent += 50; });
  CHECK(s.resets.empty());
}

void waits_while_paused(uint32_t start) {
  Simulation s{start};
  s.watchdog.pause(start, 600 * 1000);
  s.run(0, 600, [&](int) { s.sent += 9; });
  CHECK(s.resets.empty());
  s.run(600, 640, [&](int) { s.sent += 9; });
  CHECK(s.resets.size() == 1 && s.resets[0] == 630);
}

int main() {
  // The second start makes millis() wrap around to 0 during each test.
  for (uint32_t start : {0u, 0xFFFFFFFFu - 100000u}) {
    quiet_when_healthy(start);
    recovers_a_hang(start);
    backs_off_when_resets_dont_help(start);
    stays_off_when_disabled(start);
    waits_while_paused(start);
  }
  std::puts("watchdog: all tests passed");
}
