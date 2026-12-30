// Process and filesystem primitives for the single-threaded LarProg driver.
// Paths fixed at bootstrap are appended as argv elements, never shell text.
#ifndef _WIN32
#define _POSIX_C_SOURCE 200809L
#endif
#include "process.h"
#include <string.h>
#include <sys/stat.h>
#ifndef _WIN32
#include <dlfcn.h>
#endif

// Verify a registry artifact using the host crypto provider. Lazy loading
// keeps local-only projects independent of the registry backend.
static int sha256(const void *data, size_t size, unsigned char digest[32]) {
#ifdef _WIN32
  typedef LONG (WINAPI *Open)(void **, LPCWSTR, LPCWSTR, ULONG);
  typedef LONG (WINAPI *Hash)(void *, PUCHAR, ULONG, PUCHAR, ULONG, PUCHAR, ULONG);
  typedef LONG (WINAPI *Close)(void *, ULONG);
  static HMODULE lib;
  if (!lib)
    lib = LoadLibraryExW(L"bcrypt.dll", NULL, LOAD_LIBRARY_SEARCH_SYSTEM32);
  if (!lib)
    return 0;
  Open open_alg = (Open)GetProcAddress(lib, "BCryptOpenAlgorithmProvider");
  Hash hash = (Hash)GetProcAddress(lib, "BCryptHash");
  Close close_alg = (Close)GetProcAddress(lib, "BCryptCloseAlgorithmProvider");
  void *provider = NULL;
  if (!open_alg || !hash || !close_alg || open_alg(&provider, L"SHA256", NULL, 0) < 0)
    return 0;
  LONG status = hash(provider, NULL, 0, (PUCHAR)data, (ULONG)size, digest, 32);
  close_alg(provider, 0);
  return status >= 0;
#else
  static void *lib;
  if (!lib)
    lib = dlopen("libcrypto.so.3", RTLD_NOW | RTLD_LOCAL);
  if (!lib)
    lib = dlopen("libcrypto.so.1.1", RTLD_NOW | RTLD_LOCAL);
  if (!lib)
    return 0;
  unsigned char *(*hash)(const unsigned char *, size_t, unsigned char *) = dlsym(lib, "SHA256");
  return hash && hash((const unsigned char *)data, size, digest);
#endif
}

int64_t larhost_verify(const char *data, const char *expected) {
  unsigned char digest[32];
  const char hex[] = "0123456789abcdef";
  if (strlen(expected) != 64 || strlen(data) > 4 * 1024 * 1024)
    return 0;
  if (!sha256(data, strlen(data), digest))
    return -1;
  for (size_t i = 0; i < sizeof digest; ++i)
    if (expected[2 * i] != hex[digest[i] >> 4] || expected[2 * i + 1] != hex[digest[i] & 15])
      return 0;
  return 1;
}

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

// Load only the configuration beside the running executable. Never look
// in the caller's working directory for tool paths.
static char paths[9][32768];

static int absolute(const char *s) {
#ifdef _WIN32
  if (s[0] && s[1] == ':' && (s[2] == '/' || s[2] == '\\'))
    return 1;
  return !strncmp(s, "//", 2) || !strncmp(s, "\\\\", 2);
#else
  return s[0] == '/';
#endif
}

static void load_paths(void) {
  static int loaded;
  if (loaded)
    return;
  char file[sizeof sibling + 16];
  snprintf(file, sizeof file, "%slarc.paths", binary_dir());
  FILE *in = fopen(file, "rb");
  if (!in)
    fail("cannot open larc.paths beside the driver");
  for (int i = 0; i < 9; ++i) {
    char *line = paths[i];
    if (!fgets(line, sizeof paths[i], in) || !strchr(line, '\n'))
      fail("incomplete larc.paths");
    line[strcspn(line, "\r\n")] = 0;
    if (i == 0 ? strcmp(line, "LarProgPaths1") : (i != 6 && !absolute(line)))
      fail("invalid larc.paths");
  }
  if (fgetc(in) != EOF || ferror(in) || fclose(in))
    fail("invalid larc.paths");
  loaded = 1;
}

int64_t larhost_save_paths(const char *file) {
  load_paths();
  FILE *out = fopen(file, "wb");
  if (!out)
    return -1;
  for (int i = 0; i < 9; ++i)
    fprintf(out, "%s\n", paths[i]);
  int bad = ferror(out);
  return fclose(out) || bad ? -1 : 0;
}

// Keep slots synchronized with bootstrap/host.larp.
void larhost_arg(int64_t slot, const char *value) {
  if (slot < 0 || slot > 9)
    fail("invalid path slot");
  if (slot > 0 && slot < 9)
    load_paths();
  const char *prefix = slot == 9 ? binary_dir() : slot ? paths[slot] : "";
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

// The driver needs only the target and runtime flags on the first line.
// Keep that ASCII prefix until the next capture, without reopening the
// temporary file or converting the complete module to a text value.
static char first_line[128];
int64_t larhost_line_length(void) { return (int64_t)strlen(first_line); }
int64_t larhost_line_find(const char *text) {
  const char *match = strstr(first_line, text);
  return match ? match - first_line : -1;
}

static void capture_header(FILE *out) {
  first_line[0] = 0;
  if (fseek(out, 0, SEEK_SET))
    return;
  for (size_t i = 0; i < sizeof first_line; ++i) {
    int c = fgetc(out);
    if (c == '\n' || c == '\r') {
      first_line[i] = 0;
      return;
    }
    if (c < 32 || c > 126)
      break;
    first_line[i] = (char)c;
  }
  first_line[0] = 0;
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
      if (!rc)
        capture_header(out);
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
int64_t larhost_arm64(void) {
#if defined(__linux__) && defined(__aarch64__)
  return 1;
#else
  return 0;
#endif
}
#ifdef _WIN32
int64_t larhost_windows(void) { return 1; }
int64_t larhost_pid(void) { return _getpid(); }
int64_t larhost_mkdir(const char *path) { load_paths(); return _mkdir(path); }
// An executable can remain mapped briefly after the process has exited.
// Retry just the named entry, never enumerate or delete unknown children.
static int cleanup_entry(const char *path, int directory) {
  for (DWORD delay = 1; ; delay *= 2) {
    if (directory ? RemoveDirectoryA(path) : DeleteFileA(path))
      return 0;
    DWORD error = GetLastError();
    if (delay > 128 ||
        (error != ERROR_SHARING_VIOLATION && error != ERROR_ACCESS_DENIED &&
         !(directory && error == ERROR_DIR_NOT_EMPTY)))
      return -1;
    Sleep(delay);
  }
}
int64_t larhost_remove(const char *path) { return cleanup_entry(path, 0); }
int64_t larhost_rmdir(const char *path) { return cleanup_entry(path, 1); }
int64_t larhost_rename(const char *src, const char *dst) {
  return MoveFileExA(src, dst, MOVEFILE_REPLACE_EXISTING) ? 0 : -1;
}
#else
int64_t larhost_windows(void) { return 0; }
int64_t larhost_pid(void) { return getpid(); }
int64_t larhost_mkdir(const char *path) { load_paths(); return mkdir(path, 0700); }
int64_t larhost_rmdir(const char *path) { return rmdir(path); }
int64_t larhost_rename(const char *src, const char *dst) { return rename(src, dst); }
int64_t larhost_remove(const char *path) { return remove(path); }
#endif

// Cache a native object, never a linked executable. The driver queues only
// backend flags here. The path of the transient IR file is not a cache key.
static unsigned char *read_blob(const char *path, size_t *size) {
  FILE *in = fopen(path, "rb");
  if (!in) return NULL;
  long n = fseek(in, 0, SEEK_END) ? -1 : ftell(in);
  unsigned char *buf = NULL;
  if (n > 0 && n <= 256 * 1024 * 1024 && !fseek(in, 0, SEEK_SET)) {
    buf = malloc((size_t)n);
    if (buf && fread(buf, 1, (size_t)n, in) != (size_t)n) {
      free(buf);
      buf = NULL;
    }
  }
  fclose(in);
  if (buf) *size = (size_t)n;
  return buf;
}

static int object_key(const char *ir, char path[96]) {
  struct stat st;
  size_t size;
  if (!count || stat(argv_buf[0], &st)) return 0;
  unsigned char *data = read_blob(ir, &size), hash[32];
  int ok = data && sha256(data, size, hash);
  free(data);
  if (!ok) return 0;
  size_t n = 0;
  for (size_t i = 0; i < count; ++i) n += strlen(argv_buf[i]) + 1;
  char *key = malloc(n + 160);
  if (!key) return 0;
  int off = snprintf(key, 128, "larc-obj-v1:%lld:%lld:", (long long)st.st_size,
                     (long long)st.st_mtime);
  memcpy(key + off, hash, 32);
  size_t pos = off + 32;
  for (size_t i = 0; i < count; ++i) {
    size_t len = strlen(argv_buf[i]) + 1;
    memcpy(key + pos, argv_buf[i], len);
    pos += len;
  }
  ok = sha256(key, pos, hash);
  free(key);
  if (!ok) return 0;
  strcpy(path, ".lar-cache/obj-");
  size_t prefix = strlen(path);
  for (int i = 0; i < 32; ++i)
    snprintf(path + prefix + 2*i, 3, "%02x", hash[i]);
  return 1;
}

// The checksum and payload share an atomic rename, including when two
// builds finish concurrently. A truncated entry falls back to compilation.
static int transfer_object(const char *from, const char *to, int save) {
  size_t size = 0;
  unsigned char *buf = read_blob(from, &size), hash[32];
  size_t skip = save ? 0 : 32;
  int ok = size > skip && sha256(buf + skip, size - skip, hash)
      && (save || !memcmp(buf, hash, 32));
  FILE *out = ok ? fopen(to, "wb") : NULL;
  if (out) {
    ok = (!save || fwrite(hash, 1, 32, out) == 32)
      && fwrite(buf + skip, 1, size - skip, out) == size - skip;
    if (fclose(out)) ok = 0;
  }
  free(buf);
  return out && ok;
}

int64_t larhost_object(const char *ir, const char *obj) {
  char path[96];
  int cacheable = object_key(ir, path);
  if (cacheable && transfer_object(path, obj, 0)) {
    while (count) free((void *)argv_buf[--count]);
    return 1;
  }
  larhost_arg(0, "-c");
  larhost_arg(0, ir);
  larhost_arg(0, "-o");
  larhost_arg(0, obj);
  if (larhost_exec(0, "")) return -1;
  if (cacheable) {
    char tmp[256];
    larhost_mkdir(".lar-cache");
    if (snprintf(tmp, sizeof tmp, "%s.entry", obj) < (int)sizeof tmp) {
      if (!transfer_object(obj, tmp, 1) || larhost_rename(tmp, path))
        larhost_remove(tmp);
    }
  }
  return 0;
}
