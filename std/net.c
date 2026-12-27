// Blocking TCP/IPv4. Each socket allows one reader and one writer.
// Claim under the registry lock; never hold that lock across network I/O.
#ifdef _WIN32
#include <winsock2.h>
#include <ws2tcpip.h>
typedef SOCKET Socket;
#define BAD INVALID_SOCKET
#define discard closesocket
#else
#include <arpa/inet.h>
#include <errno.h>
#include <sys/socket.h>
#include <unistd.h>
typedef int Socket;
#define BAD (-1)
#define discard close
#endif
#include "locks.h"
#include <string.h>

typedef struct {
  int64_t id;
  Socket fd;
  int listener, busy;
} Entry;

static Entry sockets[CAPACITY];
enum { READING = 1, WRITING = 2 };

#ifdef _WIN32
static int ready;
static int startup(void) {
  enter();
  if (!ready) {
    WSADATA data;
    ready = WSAStartup(MAKEWORD(2, 2), &data) == 0;
  }
  int ok = ready;
  leave();
  return ok;
}
#endif

static int64_t remember(Socket fd, int listener) {
  if (fd == BAD)
    return 0;
  int64_t id = 0;
  enter();
  for (int i = 0; i < CAPACITY; i++)
    if (!sockets[i].id) {
      id = next_id();
      sockets[i] = (Entry){id, fd, listener, 0};
      break;
    }
  leave();
  if (!id)
    discard(fd);
  return id;
}
static Entry *claim(int64_t id, int listener, int flags) {
  if (id <= 0)
    return NULL;
  Entry *e = NULL;
  enter();
  for (int i = 0; i < CAPACITY; i++) {
    Entry *s = &sockets[i];
    if (s->id == id && (listener < 0 || listener == s->listener) &&
        !(s->busy & flags)) {
      s->busy |= flags;
      e = s;
      break;
    }
  }
  leave();
  return e;
}
static void release(Entry *e, int flags) {
  enter();
  e->busy &= ~flags;
  leave();
}

int64_t larstd_tcp(const char *host, int64_t port, int64_t server) {
  if (port < 0 || port > 65535 || (!server && !port))
    return 0;
#ifdef _WIN32
  if (!startup())
    return 0;
#endif
  struct sockaddr_in addr = {0};
  addr.sin_family = AF_INET;
  addr.sin_port = htons((uint16_t)port);
  if (inet_pton(AF_INET, host, &addr.sin_addr) != 1)
    return 0;
  Socket fd = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
  if (fd == BAD)
    return 0;
  int error = server ? (bind(fd, (struct sockaddr *)&addr, sizeof addr) ||
                        listen(fd, 16))
                     : connect(fd, (struct sockaddr *)&addr, sizeof addr);
  if (error) {
    discard(fd);
    return 0;
  }
  return remember(fd, server != 0);
}

int64_t larstd_port(int64_t id) {
  Entry *e = claim(id, -1, READING);
  if (!e)
    return 0;
  struct sockaddr_in addr;
#ifdef _WIN32
  int n = sizeof addr;
#else
  socklen_t n = sizeof addr;
#endif
  int rc = getsockname(e->fd, (struct sockaddr *)&addr, &n);
  release(e, READING);
  return rc ? 0 : ntohs(addr.sin_port);
}
int64_t larstd_accept(int64_t id) {
  Entry *e = claim(id, 1, READING);
  if (!e)
    return 0;
  Socket fd;
  do {
    fd = accept(e->fd, NULL, NULL);
#ifndef _WIN32
    if (fd == BAD && errno == EINTR)
      continue;
#endif
    break;
  } while (1);
  release(e, READING);
  return remember(fd, 0);
}

static int64_t send_all(int64_t id, const char *p, size_t n) {
  Entry *e = claim(id, 0, WRITING);
  if (!e)
    return -1;
  size_t sent = 0;
  while (sent < n) {
    int chunk = n - sent > 65536 ? 65536 : (int)(n - sent);
#ifdef _WIN32
    int k = send(e->fd, p + sent, chunk, 0);
#else
    ssize_t k = send(e->fd, p + sent, chunk, MSG_NOSIGNAL);
    if (k < 0 && errno == EINTR)
      continue;
#endif
    if (k <= 0)
      break;
    sent += (size_t)k;
  }
  release(e, WRITING);
  return sent == n ? (int64_t)n : -1;
}

int64_t larstd_send(int64_t id, const char *s) {
  return send_all(id, s, strlen(s));
}
int64_t larstd_send_byte(int64_t id, int64_t value) {
  if (value < 0 || value > 255)
    return -1;
  unsigned char b = (unsigned char)value;
  return send_all(id, (const char *)&b, 1);
}
int64_t larstd_recv(int64_t id) {
  Entry *e = claim(id, 0, READING);
  if (!e)
    return -2;
  unsigned char b;
#ifdef _WIN32
  int n = recv(e->fd, (char *)&b, 1, 0);
#else
  ssize_t n;
  do {
    n = recv(e->fd, &b, 1, 0);
  } while (n < 0 && errno == EINTR);
#endif
  release(e, READING);
  return n > 0 ? (int)b : n == 0 ? -1 : -2;
}

int64_t larstd_disconnect(int64_t id) {
  Entry *e = claim(id, -1, READING | WRITING);
  if (!e)
    return 0;
  Socket fd = e->fd;
  enter();
  e->id = 0;
  leave();
  return discard(fd) == 0;
}
