// The TCP bridge, with real sockets on this computer and a simulated UART.
#include "../components/stream_server/stream_server.h"

#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <thread>

#define CHECK(condition) \
  do { \
    if (!(condition)) { \
      std::printf("%s:%d: failed: %s\n", __FILE__, __LINE__, #condition); \
      std::exit(1); \
    } \
  } while (0)

using esphome::socket::Socket;

constexpr uint16_t PORT = 16638;
constexpr size_t BUFFER = 64;

int connect_client() {
  sockaddr_in address{};
  address.sin_family = AF_INET;
  address.sin_port = htons(PORT);
  address.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
  const int fd = ::socket(AF_INET, SOCK_STREAM, 0);
  CHECK(::connect(fd, (sockaddr *) &address, sizeof(address)) == 0);
  ::fcntl(fd, F_SETFL, O_NONBLOCK);
  return fd;
}

// Runs the component until done() is true, for up to 2 seconds.
template<typename F> void run_until(StreamServerComponent &server, F done) {
  for (int i = 0; i < 2000; i++) {
    server.loop();
    if (done())
      return;
    std::this_thread::sleep_for(std::chrono::milliseconds(1));
  }
  CHECK(!"timed out");
}

void expect(StreamServerComponent &server, int client, const std::string &wanted) {
  std::string got;
  run_until(server, [&] {
    char data[256];
    const ssize_t len = ::read(client, data, sizeof(data));
    if (len > 0)
      got.append(data, len);
    return got.size() >= wanted.size();
  });
  CHECK(got == wanted);
}

int main() {
  esphome::uart::UARTComponent uart;
  StreamServerComponent server(&uart);
  server.set_port(PORT);
  server.set_buffer_size(BUFFER);
  server.setup();

  const int first = connect_client();
  const int second = connect_client();
  run_until(server, [] { return Socket::nodelay_count == 2; });  // small frames are sent at once

  // From the network to the E72
  CHECK(::write(first, "hello", 5) == 5);
  run_until(server, [&] { return uart.written.size() == 5; });
  CHECK(uart.written == "hello");
  CHECK(server.get_bytes_to_uart() == 5);

  // From the E72 to every client, unchanged. The rounds wrap around the 64-byte buffer many times.
  uint32_t total = 0;
  for (int round = 0; round < 50; round++) {
    std::string data;
    for (int i = 0; i < 37; i++)
      data += (char) (round * 37 + i);  // every byte value, including 0
    uart.incoming.insert(uart.incoming.end(), data.begin(), data.end());
    expect(server, first, data);
    expect(server, second, data);
    total += data.size();
    CHECK(server.get_bytes_from_uart() == total);
  }

  // One client leaving doesn't disturb the other
  ::close(second);
  uart.incoming.insert(uart.incoming.end(), {'b', 'y', 'e'});
  expect(server, first, "bye");

  ::close(first);
  server.on_shutdown();
  std::puts("stream_server: all tests passed");
}
