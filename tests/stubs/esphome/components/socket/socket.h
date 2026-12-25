#pragma once
#include <arpa/inet.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <sys/socket.h>
#include <sys/uio.h>
#include <unistd.h>

#include <algorithm>
#include <cerrno>
#include <memory>
#include <span>
namespace esphome::socket {
constexpr size_t SOCKADDR_STR_LEN = 46;

class Socket {
 public:
  explicit Socket(int fd) : fd_(fd) {}
  ~Socket() { ::close(this->fd_); }
  std::unique_ptr<Socket> accept(sockaddr *address, socklen_t *len) {
    const int fd = ::accept(this->fd_, address, len);
    return fd < 0 ? nullptr : std::make_unique<Socket>(fd);
  }
  int bind(const sockaddr *address, socklen_t len) {
    const int yes = 1;
    this->setsockopt(SOL_SOCKET, SO_REUSEADDR, &yes, sizeof(yes));
    return ::bind(this->fd_, address, len);
  }
  int listen(int backlog) { return ::listen(this->fd_, backlog); }
  int setblocking(bool blocking) { return ::fcntl(this->fd_, F_SETFL, blocking ? 0 : O_NONBLOCK); }
  int setsockopt(int level, int name, const void *value, socklen_t len) {
    if (level == IPPROTO_TCP && name == TCP_NODELAY)
      nodelay_count++;
    return ::setsockopt(this->fd_, level, name, value, len);
  }
  int shutdown(int how) { return ::shutdown(this->fd_, how); }
  ssize_t read(void *data, size_t len) { return ::read(this->fd_, data, len); }
  ssize_t writev(const iovec *parts, int count) { return ::writev(this->fd_, parts, count); }
  size_t getpeername_to(std::span<char, SOCKADDR_STR_LEN> name) {
    name[0] = '?';
    return 1;
  }
  static inline int nodelay_count = 0;

 private:
  int fd_;
};
using ListenSocket = Socket;

inline std::unique_ptr<Socket> socket_ip_loop_monitored(int type, int) {
  return std::make_unique<Socket>(::socket(AF_INET, type, 0));
}
inline socklen_t set_sockaddr_any(sockaddr *address, socklen_t, uint16_t port) {
  auto *in = reinterpret_cast<sockaddr_in *>(address);
  *in = {};
  in->sin_family = AF_INET;
  in->sin_port = htons(port);
  in->sin_addr.s_addr = htonl(INADDR_LOOPBACK);
  return sizeof(*in);
}
}  // namespace esphome::socket
