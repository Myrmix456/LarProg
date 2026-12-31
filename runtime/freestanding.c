// Process entry and output without a C runtime.
#include "../compiler/include/utf8.h"
#include <stddef.h>
#include <stdint.h>

extern int lp_start(void);

#ifdef _WIN32
__declspec(dllimport) void *GetStdHandle(unsigned);
__declspec(dllimport) int WriteFile(void *, const void *, unsigned, unsigned *,
                                    void *);
__declspec(dllimport) __declspec(noreturn) void ExitProcess(unsigned);

static _Noreturn void finish(int code) { ExitProcess((unsigned)code); }
void mainCRTStartup(void) { finish(lp_start()); }

static int64_t output(int fd, const char *p, size_t size) {
  unsigned n = 0;
  if (!WriteFile(GetStdHandle(fd == 1 ? -11u : -12u), p, (unsigned)size, &n,
                 NULL))
    return -1;
  return n;
}
#elif defined(__linux__) && defined(__riscv) && __riscv_xlen == 64
// Linux RV64 uses a7 for the syscall number and a0 for the result.
// No CRT initializes gp. The driver disables linker relaxation.
static _Noreturn void finish(int code) {
  register long status __asm__("a0") = code;
  register long nr __asm__("a7") = 93;
  __asm__ volatile("ecall" : : "r"(status), "r"(nr) : "memory");
  __builtin_unreachable();
}
__asm__(".text\n.globl _start\n_start:\n"
        "call lp_start\nli a7,93\necall\nebreak\n");

static int64_t output(int fd, const char *p, size_t size) {
  long n;
  do {
    register long result __asm__("a0") = fd;
    register const char *buf __asm__("a1") = p;
    register size_t count __asm__("a2") = size;
    register long nr __asm__("a7") = 64;
    __asm__ volatile("ecall" : "+r"(result) : "r"(buf), "r"(count), "r"(nr)
                     : "memory");
    n = result;
  } while (n == -4);
  return n;
}
#elif defined(__linux__) && defined(__aarch64__)
// Linux arm64 passes syscall arguments in x0..x5 and the number in x8.
static _Noreturn void finish(int code) {
  register long status __asm__("x0") = code;
  register long nr __asm__("x8") = 93;
  __asm__ volatile("svc #0" : : "r"(status), "r"(nr) : "memory", "cc");
  __builtin_unreachable();
}
__asm__(".text\n.globl _start\n_start:\n"
        "bl lp_start\nmov x8,#93\nsvc #0\nbrk #0\n");

static int64_t output(int fd, const char *p, size_t size) {
  long n;
  do {
    register long result __asm__("x0") = fd;
    register const char *buf __asm__("x1") = p;
    register size_t count __asm__("x2") = size;
    register long nr __asm__("x8") = 64;
    __asm__ volatile("svc #0" : "+r"(result) : "r"(buf), "r"(count), "r"(nr)
                     : "memory", "cc");
    n = result;
  } while (n == -4);
  return n;
}
#else
static _Noreturn void finish(int code) {
  __asm__ volatile("syscall"
                   :
                   : "a"(60L), "D"((long)code)
                   : "rcx", "r11", "memory");
  __builtin_unreachable();
}
// The kernel enters with a 16-byte aligned stack and no return address.
__asm__(".text\n.globl _start\n_start:\n"
        "call lp_start\nmov %eax,%edi\nmov $60,%eax\nsyscall\nud2\n");

static int64_t output(int fd, const char *p, size_t size) {
  long n;
  do {
    __asm__ volatile("syscall"
                     : "=a"(n)
                     : "a"(1L), "D"((long)fd), "S"(p), "d"(size)
                     : "rcx", "r11", "memory");
  } while (n == -4); // EINTR
  return n;
}
#endif

// LLVM may lower aggregate copies and initialization to these calls.
void *memcpy(void *dst, const void *src, size_t n) {
  for (size_t i = 0; i < n; ++i)
    ((unsigned char *)dst)[i] = ((const unsigned char *)src)[i];
  return dst;
}
void *memset(void *dst, int byte, size_t n) {
  for (size_t i = 0; i < n; ++i)
    ((unsigned char *)dst)[i] = (unsigned char)byte;
  return dst;
}

static void write_all(int fd, const char *p, size_t size) {
  while (size) {
    int64_t n = output(fd, p, size);
    if (n <= 0)
      finish(2);
    size -= (size_t)n;
    p += n;
  }
}
int64_t lp_bytes(const char *s) {
  int64_t n = 0;
  while (s[n])
    ++n;
  return n;
}
static void line(int fd, const char *s) {
  write_all(fd, s, (size_t)lp_bytes(s));
  write_all(fd, "\n", 1);
}
int64_t lp_equal(const char *a, const char *b) {
  while (*a && *a == *b) {
    ++a;
    ++b;
  }
  return *a == *b;
}

// Only validated literals and compile-time strings can reach this runtime.
int64_t lp_chars(const char *s) {
  int64_t n = 0;
  while (*s) {
    if (decode_utf8(&s) < 0)
      finish(2);
    ++n;
  }
  return n;
}
int64_t lp_code(const char *s, int64_t index) {
  while (index >= 0 && *s) {
    int code = decode_utf8(&s);
    if (code < 0)
      finish(2);
    if (index-- == 0)
      return code;
  }
  line(2, "LP: text index out of bounds");
  finish(2);
}
void lp_line(const char *s) { line(1, s); }
void lp_show(int64_t value) {
  char buf[22];
  char *p = buf + sizeof buf;
  *--p = '\n';
  uint64_t n = value < 0 ? 0 - (uint64_t)value : (uint64_t)value;
  do {
    *--p = (char)('0' + n % 10);
    n /= 10;
  } while (n);
  if (value < 0)
    *--p = '-';
  write_all(1, p, (size_t)(buf + sizeof buf - p));
}
void lp_bounds(int64_t index, int64_t size) {
  if (index < 0 || index >= size) {
    line(2, "LP: index out of bounds");
    finish(2);
  }
}
void lp_range(int64_t begin, int64_t end, int64_t size) {
  if (begin < 0 || begin > end || end > size) {
    line(2, "LP: slice out of bounds");
    finish(2);
  }
}
_Noreturn void lp_fault(void) {
  line(2, "LP: invalid division");
  finish(2);
}
