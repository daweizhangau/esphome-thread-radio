#pragma once
#include <cstddef>
#include <cstdint>
#include <deque>
#include <string>
namespace esphome::uart {
class UARTComponent {
 public:
  std::deque<uint8_t> incoming;  // from the E72
  std::string written;           // to the E72

  int available() { return this->incoming.size(); }
  bool read_array(uint8_t *data, size_t len) {
    for (size_t i = 0; i < len; i++) {
      data[i] = this->incoming.front();
      this->incoming.pop_front();
    }
    return true;
  }
  void write_array(const uint8_t *data, size_t len) { this->written.append((const char *) data, len); }
};
}  // namespace esphome::uart
