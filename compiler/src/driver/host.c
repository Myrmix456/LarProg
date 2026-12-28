// Process and filesystem primitives for the single-threaded LarProg driver.
// Paths fixed at bootstrap are appended as argv elements, never shell text.
#ifndef _WIN32
#define _POSIX_C_SOURCE 200809L
#endif
#include "host_config.h"
#include "process.h"
#include <string.h>

static const char **argv_buf;
static size_t count, capacity;
static char sibling[32768];

static void fail(const char *msg) {
  fprintf(stderr, "larc: %s\n", msg);
  exit(1);
}

static const char *binary_dir(void) {
  if (*sibling)
    return sibling;
#ifdef _WIN32
  DWORD n = GetModuleFileNameA(NULL, sibling, sizeof sibling);
  if (!n || n >= sizeof sibling)
    fail("cannot locate executable");
#else
  ssize_t n = readlink("/proc/self/exe", sibling, sizeof sibling);
  if (n <= 0 || (size_t)n >= sizeof sibling)
    fail("cannot locate executable");
#endif
  while (n && sibling[n-1] != '/' && sibling[n-1] != '\\')
    n--;
  if (!n)
    fail("missing executable directory");
  sibling[n] = 0;
  return sibling;
}

// Keep slots synchronized with bootstrap/host.larp.
void larhost_arg(int64_t slot, const char *value) {
  static const char *paths[] = {"", ROOT_PATH, CC_PATH, SEED_PATH, CTEST_PATH,
                                BUILD_PATH, CONFIG_NAME, SUPPORT_PATH};
  if (slot < 0 || slot > 8)
    fail("invalid path slot");
  const char *prefix = slot == 8 ? binary_dir() : paths[slot];
  if (count + 1 >= capacity) {
    capacity = capacity ? capacity * 2 : 32;
    argv_buf = realloc(argv_buf, capacity * sizeof *argv_buf);
    if (!argv_buf)
      fail("cannot allocate argument vector");
  }
  size_t size = strlen(prefix) + strlen(value) + 1;
  char *arg = malloc(size);
  if (!arg)
    fail("cannot allocate argument");
  snprintf(arg, size, "%s%s", prefix, value);
  argv_buf[count++] = arg;
  argv_buf[count] = NULL;
}

int64_t larhost_exec(int64_t mode, const char *path) {
  if (!count)
    fail("empty command");
  int rc = 1;
  if (mode == 0)
    rc = execute(argv_buf);
  else if (mode == 1)
    rc = compile_to(stderr, argv_buf);
  else {
    FILE *out = fopen(path, "w+b");
    if (out) {
      rc = compile_to(out, argv_buf);
      if (rc && !fseek(out, 0, SEEK_SET))
        report_error(out);
      if (fclose(out))
        rc = 1;
    } else
      perror(path);
  }
  while (count)
    free((void *)argv_buf[--count]);
  return rc;
}

int64_t larhost_zig(void) { return HAS_ZIG; }
#ifdef _WIN32
int64_t larhost_windows(void) { return 1; }
int64_t larhost_pid(void) { return _getpid(); }
int64_t larhost_mkdir(const char *path) { return _mkdir(path); }
int64_t larhost_rmdir(const char *path) { return _rmdir(path); }
int64_t larhost_rename(const char *src, const char *dst) {
  return MoveFileExA(src, dst, MOVEFILE_REPLACE_EXISTING) ? 0 : -1;
}
#else
int64_t larhost_windows(void) { return 0; }
int64_t larhost_pid(void) { return getpid(); }
int64_t larhost_mkdir(const char *path) { return mkdir(path, 0700); }
int64_t larhost_rmdir(const char *path) { return rmdir(path); }
int64_t larhost_rename(const char *src, const char *dst) { return rename(src, dst); }
#endif
int64_t larhost_remove(const char *path) { return remove(path); }
