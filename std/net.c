// Blocking TCP and UDP. Each socket allows one reader and one writer.
// Claim under the registry lock; never hold that lock across network I/O.
#ifdef _WIN32
#include <winsock2.h>
#include <ws2tcpip.h>
typedef SOCKET Socket;
typedef int AddressSize;
#define BAD INVALID_SOCKET
#define discard closesocket
#else
#ifndef _POSIX_C_SOURCE
#define _POSIX_C_SOURCE 200809L
#endif
#include <arpa/inet.h>
#include <errno.h>
#include <netdb.h>
#ifdef __linux__
#include <sys/epoll.h>
#else
#include <poll.h>
#endif
#include <sys/socket.h>
#include <unistd.h>
typedef int Socket;
typedef socklen_t AddressSize;
#define BAD (-1)
#define discard close
#endif
#include "locks.h"
#include "aio.h"
#include "../compiler/include/utf8.h"
#include <stdio.h>
#include <stdlib.h>
#include "budget.h"
#include <string.h>

const char *lp_concat(const char *, const char *);

typedef struct {
  int64_t id;
  Socket fd;
  int kind, busy;
#ifdef _WIN32
  HANDLE port;
  OVERLAPPED operation;
  int pending;
  char peek;
#elif defined(__linux__)
  int poller;
#endif
} Entry;

static Entry sockets[CAPACITY];
enum { READING = 1, WRITING = 2 };
enum { STREAM, LISTENER, DATAGRAM };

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

static int64_t remember(Socket fd, int kind) {
  if (fd == BAD)
    return 0;
  int64_t id = 0;
  enter();
  for (int i = 0; i < CAPACITY; i++)
    if (!sockets[i].id) {
      id = next_id();
      sockets[i] = (Entry){.id = id, .fd = fd, .kind = kind};
      break;
    }
  leave();
  if (!id)
    discard(fd);
  return id;
}
static Entry *claim(int64_t id, int kind, int flags) {
  if (id <= 0)
    return NULL;
  Entry *e = NULL;
  enter();
  for (int i = 0; i < CAPACITY; i++) {
    Entry *s = &sockets[i];
    if (s->id == id && (kind < 0 || kind == s->kind) &&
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

static struct addrinfo *addresses(const char *host, int64_t port, int family, int udp) {
  if (!*host || port < 0 || port > 65535)
    return NULL;
#ifdef _WIN32
  if (!startup())
    return NULL;
#endif
  struct addrinfo hints = {0}, *list = NULL;
  hints.ai_family = family;
  hints.ai_socktype = udp ? SOCK_DGRAM : SOCK_STREAM;
  hints.ai_protocol = udp ? IPPROTO_UDP : IPPROTO_TCP;
  char service[6];
  snprintf(service, sizeof service, "%d", (int)port);
  return getaddrinfo(host, service, &hints, &list) ? NULL : list;
}

const char *lp_resolve(const char *host, int64_t *family) {
  int af = *family == 4 ? AF_INET : *family == 6 ? AF_INET6 : AF_UNSPEC;
  *family = 0;
  struct addrinfo *list = addresses(host, 0, af, 0);
  if (!list)
    return "";
  char ip[INET6_ADDRSTRLEN + 16];
  int ok = !getnameinfo(list->ai_addr, (AddressSize)list->ai_addrlen, ip,
                        sizeof ip, NULL, 0, NI_NUMERICHOST);
  if (ok) *family = list->ai_family == AF_INET ? 4 : 6;
  freeaddrinfo(list);
  return ok ? lp_concat(ip, "") : "";
}

static int64_t open_socket(const char *host, int64_t port, int kind) {
  if (kind == STREAM && !port)
    return 0;
  struct addrinfo *list = addresses(host, port, AF_UNSPEC, kind == DATAGRAM);
  if (!list)
    return 0;
  int64_t id = 0;
  for (const struct addrinfo *a = list; a; a = a->ai_next) {
    Socket fd = socket(a->ai_family, a->ai_socktype, a->ai_protocol);
    if (fd == BAD)
      continue;
    AddressSize n = (AddressSize)a->ai_addrlen;
    int error = kind == STREAM ? connect(fd, a->ai_addr, n)
                               : bind(fd, a->ai_addr, n);
    if (!error && kind == LISTENER)
      error = listen(fd, 16);
    if (!error) {
      id = remember(fd, kind);
      break;
    }
    discard(fd);
  }
  freeaddrinfo(list);
  return id;
}

int64_t larstd_tcp(const char *host, int64_t port, int64_t server) {
  return open_socket(host, port, server ? LISTENER : STREAM);
}

int64_t larstd_udp_bind(const char *host, int64_t port) {
  return open_socket(host, port, DATAGRAM);
}

int64_t larstd_udp_send(int64_t id, const char *host, int64_t port, const char *data) {
  size_t bytes = strlen(data);
  if (!port || bytes > 65507)
    return -1;
  Entry *e = claim(id, DATAGRAM, WRITING);
  if (!e)
    return -1;
  struct sockaddr_storage local;
  AddressSize length = sizeof local;
  int64_t sent = -1;
  if (!getsockname(e->fd, (struct sockaddr *)&local, &length)) {
    struct addrinfo *list = addresses(host, port, local.ss_family, 1);
    if (list) {
      AddressSize n = (AddressSize)list->ai_addrlen;
#ifdef _WIN32
      sent = sendto(e->fd, data, (int)bytes, 0, list->ai_addr, n);
#else
      do {
        sent = sendto(e->fd, data, bytes, 0, list->ai_addr, n);
      } while (sent < 0 && errno == EINTR);
#endif
      freeaddrinfo(list);
    }
  }
  release(e, WRITING);
  return sent;
}

const char *lp_udp_receive(int64_t id, int64_t *status) {
  *status = -1;
  Entry *e = claim(id, DATAGRAM, READING);
  if (!e)
    return "";
  char *data = lp_malloc(65536);
  int n = -1;
  if (data) {
#ifdef _WIN32
    n = recv(e->fd, data, 65535, 0);
#else
    do {
      n = (int)recv(e->fd, data, 65535, 0);
    } while (n < 0 && errno == EINTR);
#endif
  }
  release(e, READING);
  const char *result = "";
  if (n >= 0) {
    data[n] = 0;
    const char *p = data;
    while (*p && decode_utf8(&p) >= 0) {}
    if (p == data + n) {
      *status = n;
      result = lp_concat(data, "");
    } else {
      *status = -2;
    }
  }
  lp_free(data);
  return result;
}

int64_t larstd_port(int64_t id) {
  Entry *e = claim(id, -1, READING);
  if (!e)
    return 0;
  struct sockaddr_storage addr;
  AddressSize n = sizeof addr;
  int rc = getsockname(e->fd, (struct sockaddr *)&addr, &n);
  release(e, READING);
  if (rc) return 0;
  if (addr.ss_family == AF_INET6)
    return ntohs(((struct sockaddr_in6 *)&addr)->sin6_port);
  return ntohs(((struct sockaddr_in *)&addr)->sin_port);
}
int64_t larstd_accept(int64_t id) {
  Entry *e = claim(id, LISTENER, READING);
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
  return remember(fd, STREAM);
}

static int64_t send_all(int64_t id, const char *p, size_t n) {
  Entry *e = claim(id, STREAM, WRITING);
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
  Entry *e = claim(id, STREAM, READING);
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

void *lp_net_reader(int64_t id) {
  Entry *e = claim(id, STREAM, READING);
  if (!e) return NULL;
#ifdef _WIN32
  // A socket stays associated with the same completion port until close.
  if (!e->port)
    e->port = CreateIoCompletionPort((HANDLE)e->fd, NULL, 0, 1);
  if (!e->port) {
    release(e, READING);
    return NULL;
  }
#elif defined(__linux__)
  struct epoll_event event = {.events = EPOLLIN | EPOLLRDHUP};
  e->poller = epoll_create1(EPOLL_CLOEXEC);
  if (e->poller < 0 || epoll_ctl(e->poller, EPOLL_CTL_ADD, e->fd, &event)) {
    if (e->poller >= 0) close(e->poller);
    release(e, READING);
    return NULL;
  }
#endif
  return e;
}
void lp_net_release_reader(void *reader) {
  Entry *e = reader;
#ifdef _WIN32
  if (e->pending) {
    // Drain even if completion won the race with cancellation. The next
    // lease cannot reuse OVERLAPPED until the kernel has finished with it.
    CancelIoEx((HANDLE)e->fd, &e->operation);
    DWORD bytes;
    ULONG_PTR key;
    OVERLAPPED *op = NULL;
    GetQueuedCompletionStatus(e->port, &bytes, &key, &op, INFINITE);
    e->pending = 0;
  }
#elif defined(__linux__)
  close(e->poller);
#endif
  release(e, READING);
}

// Returns a byte, EOF (-1), failure (-2), or pending (-3). There is only
// one reader, so no concurrent receive can drain the signalled byte.
int lp_net_poll_byte(void *reader, int timeout_ms) {
  Entry *e = reader;
  unsigned char byte;
#ifdef _WIN32
  // A timed wait leaves the peek outstanding. Cancelling it cannot consume
  // a byte that the next reader should receive.
  if (!e->pending) {
    WSABUF buf = {1, &e->peek};
    DWORD flags = MSG_PEEK;
    memset(&e->operation, 0, sizeof e->operation);
    if (WSARecv(e->fd, &buf, 1, NULL, &flags, &e->operation, NULL)
        && WSAGetLastError() != WSA_IO_PENDING) return -2;
    e->pending = 1;
  }
  OVERLAPPED *op = NULL;
  DWORD bytes = 0;
  ULONG_PTR key;
  BOOL ok = GetQueuedCompletionStatus(e->port, &bytes, &key, &op, (DWORD)timeout_ms);
  if (!op) return GetLastError() == WAIT_TIMEOUT ? -3 : -2;
  e->pending = 0;
  if (!ok) return -2;
  if (!bytes) return -1;
  int n = recv(e->fd, (char *)&byte, 1, 0);
  if (n < 0 && WSAGetLastError() == WSAEWOULDBLOCK)
    return -3;
#else
#ifdef __linux__
  struct epoll_event event;
  int ready = epoll_wait(e->poller, &event, 1, timeout_ms);
  if (!ready || (ready < 0 && errno == EINTR)) return -3;
  if (ready < 0) return -2;
#else
  struct pollfd fd = {e->fd, POLLIN, 0};
  int ready = poll(&fd, 1, timeout_ms);
  if (!ready || (ready < 0 && errno == EINTR))
    return -3;
  if (ready < 0 || !(fd.revents & (POLLIN | POLLHUP)))
    return -2;
#endif
  ssize_t n = recv(e->fd, &byte, 1, MSG_DONTWAIT);
  if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR))
    return -3;
#endif
  return n > 0 ? (int)byte : n == 0 ? -1 : -2;
}

int64_t larstd_disconnect(int64_t id) {
  Entry *e = claim(id, -1, READING | WRITING);
  if (!e)
    return 0;
  Socket fd = e->fd;
#ifdef _WIN32
  if (e->port) CloseHandle(e->port);
#endif
  enter();
  e->id = 0;
  leave();
  return discard(fd) == 0;
}
