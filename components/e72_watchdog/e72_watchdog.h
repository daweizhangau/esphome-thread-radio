#pragma once

#include <cstdint>

// Decides when to reset the E72, from the bridge's byte counters.
//
// A healthy E72 answers every request, so the only sign of a hang is a client
// that keeps sending with nothing coming back. No traffic at all is normal.
struct E72Watchdog {
  static constexpr uint32_t SILENCE_MS = 30 * 1000;           // unanswered for this long
  static constexpr uint32_t MIN_SENDS = 2;                    // in at least this many checks
  static constexpr uint32_t RETRY_MS = 60 * 1000;             // between resets
  static constexpr uint32_t SLOW_RETRY_MS = 10 * 60 * 1000;   // once resets don't help
  static constexpr uint32_t FAST_RESETS = 3;

  uint32_t resets{0};  // since the ESP started
  bool silent{false};  // the E72 owes an answer for longer than SILENCE_MS

  void pause(uint32_t now, uint32_t duration) {
    this->paused_ = true;
    this->pause_start_ = now;
    this->pause_ms_ = duration;
  }

  // Call about once a second. Returns true when the E72 should be reset now.
  bool check(uint32_t now, uint32_t sent, uint32_t received, bool enabled) {
    const bool got_data = received != this->last_received_;
    const bool sent_data = sent != this->last_sent_;
    this->last_received_ = received;
    this->last_sent_ = sent;

    if (this->paused_ && now - this->pause_start_ >= this->pause_ms_)
      this->paused_ = false;

    if (got_data)
      this->failed_resets_ = 0;
    if (got_data || !enabled || this->paused_) {
      this->sends_ = 0;
      this->silent = false;
      return false;
    }

    if (sent_data && this->sends_++ == 0)
      this->first_send_ = now;
    if (this->sends_ < MIN_SENDS || now - this->first_send_ < SILENCE_MS)
      return false;
    this->silent = true;

    const uint32_t wait = this->failed_resets_ < FAST_RESETS ? RETRY_MS : SLOW_RETRY_MS;
    if (this->failed_resets_ > 0 && now - this->last_reset_ < wait)
      return false;

    this->last_reset_ = now;
    this->failed_resets_++;
    this->resets++;
    this->sends_ = 0;  // give the E72 a fresh chance to answer
    return true;
  }

 private:
  uint32_t last_sent_{0};
  uint32_t last_received_{0};
  uint32_t first_send_{0};
  uint32_t sends_{0};
  uint32_t last_reset_{0};
  uint32_t failed_resets_{0};
  uint32_t pause_start_{0};
  uint32_t pause_ms_{0};
  bool paused_{false};
};

inline E72Watchdog e72_watchdog;
