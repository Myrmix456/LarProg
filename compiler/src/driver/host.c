// Process and filesystem primitives for the single-threaded LarProg driver.
// Paths fixed at bootstrap are appended as argv elements, never shell text.
#ifndef _WIN32
#define _POSIX_C_SOURCE 200809L
#endif
#define LP_UTF8_DRIVER
#include "../../include/lp_paths.h"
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
  wchar_t path[32768];
  DWORD n = GetModuleFileNameW(NULL, path, 32768);
  if (!n || n >= 32768) fail("cannot locate executable");
  int bytes = WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, path, -1,
                                  sibling, sizeof sibling, NULL, NULL);
  if (!bytes) fail("invalid or oversized executable path");
  n = (DWORD)bytes - 1;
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
  FILE *in = lp_fopen(file, "rb");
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
  FILE *out = lp_fopen(file, "wb");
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
  if ((slot == 3 || slot == 4) && !strcmp(paths[6], "BinarySDK"))
    fail("larc test and --compiler=c require a source build");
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
    FILE *out = lp_fopen(path, "w+b");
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

// Only the single-threaded driver changes directory. Each component is
// checked before descent. On failure the caller exits without further IO.
int64_t larhost_member(const char *path) {
#ifdef _WIN32
  static wchar_t root[32768];
#else
  static char root[32768];
#endif
  if (!root[0]) {
#ifdef _WIN32
    if (!_wgetcwd(root, 32768)) return -1;
#else
    if (!getcwd(root, sizeof root)) return -1;
#endif
  }
  if (!*path) {
#ifdef _WIN32
    return _wchdir(root);
#else
    return chdir(root);
#endif
  }
  for (;;) {
    size_t n = strcspn(path, "/");
    char name[256];
    if (!n || n >= sizeof name || path[n-1] == '.' || path[n-1] == ' ' ||
        strcspn(path, ":\\") < n)
      return -1;
    memcpy(name, path, n);
    name[n] = 0;
#ifdef _WIN32
    wchar_t *wide = lp_wide(name);
    if (!wide) return -1;
    DWORD attr = GetFileAttributesW(wide);
    int bad = attr == INVALID_FILE_ATTRIBUTES || (attr & FILE_ATTRIBUTE_REPARSE_POINT) ||
              !(attr & FILE_ATTRIBUTE_DIRECTORY) || _wchdir(wide);
    free(wide);
    if (bad) return -1;
#else
    struct stat st;
    if (lstat(name, &st) || !S_ISDIR(st.st_mode) || chdir(name)) return -1;
#endif
    if (!path[n]) return 0;
    path += n + 1;
  }
}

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
int64_t larhost_mkdir(const char *path) {
  load_paths();
  wchar_t *wide = lp_wide(path);
  int rc = wide ? _wmkdir(wide) : -1;
  free(wide);
  return rc;
}
// An executable can remain mapped briefly after the process has exited.
// Retry just the named entry, never enumerate or delete unknown children.
static int cleanup_wide(const wchar_t *path, int directory) {
  for (DWORD delay = 1; ; delay *= 2) {
    if (directory ? RemoveDirectoryW(path) : DeleteFileW(path))
      return 0;
    DWORD error = GetLastError();
    if (delay > 128 ||
        (error != ERROR_SHARING_VIOLATION && error != ERROR_ACCESS_DENIED &&
         !(directory && error == ERROR_DIR_NOT_EMPTY)))
      return -1;
    Sleep(delay);
  }
}
static int cleanup_entry(const char *path, int directory) {
  wchar_t *wide = lp_wide(path);
  int rc = wide ? cleanup_wide(wide, directory) : -1;
  free(wide);
  return rc;
}
int64_t larhost_remove(const char *path) { return cleanup_entry(path, 0); }
int64_t larhost_rmdir(const char *path) { return cleanup_entry(path, 1); }
int64_t larhost_rename(const char *src, const char *dst) {
  wchar_t *from = lp_wide(src), *to = lp_wide(dst);
  int rc = from && to && MoveFileExW(from, to, MOVEFILE_REPLACE_EXISTING) ? 0 : -1;
  free(from);
  free(to);
  return rc;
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
  FILE *in = lp_fopen(path, "rb");
  if (!in) return NULL;
  long n = fseek(in, 0, SEEK_END) ? -1 : ftell(in);
  unsigned char *buf = NULL;
  if (n >= 0 && n <= 256 * 1024 * 1024 && !fseek(in, 0, SEEK_SET)) {
    buf = malloc(n ? (size_t)n : 1);
    if (buf && fread(buf, 1, (size_t)n, in) != (size_t)n) {
      free(buf);
      buf = NULL;
    }
  }
  fclose(in);
  if (buf) *size = (size_t)n;
  return buf;
}

static int cache_key(const char *input, char path[96], const char *prefix, size_t stage) {
  size_t size;
  if (!count) return 0;
#ifdef _WIN32
  struct _stat64 st;
  wchar_t *wide = lp_wide(argv_buf[0]);
  int bad = !wide || _wstat64(wide, &st);
  free(wide);
  if (bad) return 0;
#else
  struct stat st;
  if (stat(argv_buf[0], &st)) return 0;
#endif
  unsigned char *data = read_blob(input, &size), hash[32];
  int ok = data && size && sha256(data, size, hash);
  free(data);
  if (!ok) return 0;
  size_t n = 0;
  for (size_t i = 0; i < count; ++i) n += strlen(argv_buf[i]) + 1;
  char *key = malloc(n + 160);
  if (!key) return 0;
  int off = snprintf(key, 128, "larc-%s-v1:%lld:%lld:", prefix, (long long)st.st_size,
                     (long long)st.st_mtime);
  memcpy(key + off, hash, 32);
  size_t pos = off + 32;
  for (size_t i = 0; i < count; ++i) {
    const char *arg = argv_buf[i] + (i == 1 ? stage : 0);
    size_t len = strlen(arg) + 1;
    memcpy(key + pos, arg, len);
    pos += len;
  }
  ok = sha256(key, pos, hash);
  free(key);
  if (!ok) return 0;
  size_t base = (size_t)snprintf(path, 96, ".lar-cache/%s-", prefix);
  for (int i = 0; i < 32; ++i)
    snprintf(path + base + 2*i, 3, "%02x", hash[i]);
  return 1;
}

// An IR entry contains a checksum over its key, dependency list and LLVM
// bytes. Each dependency is a tag, a NUL-terminated path and a SHA-256.
// The package resolver stages its inputs under a new directory each time.
// Only paths inside that directory are relative to the current stage.
static int restore_graph(const char *path, const char *ir, const char *stage) {
  size_t length = 0, key = strlen(path) + 1;
  unsigned char hash[32], *buf = read_blob(path, &length);
  int ok = 0;
  if (!buf || length <= 32 + key || memcmp(buf + 32, path, key)
      || !sha256(buf + 32, length - 32, hash) || memcmp(buf, hash, 32))
    goto done;
  size_t p = 32 + key, files = 0;
  while (p < length && buf[p]) {
    unsigned tag = buf[p++];
    if (++files > 16384 || (tag != 'F' && tag != 'S')) goto done;
    const unsigned char *end = memchr(buf + p, 0, length - p);
    if (!end || end == buf + p || end - (buf + p) > 1024) goto done;
    const char *name = (const char *)buf + p;
    char joined[1152];
    if (tag == 'S') {
      if (!*stage || strchr(name, '/') || strchr(name, '\\')) goto done;
      snprintf(joined, sizeof joined, "%s%s", stage, name);
      name = joined;
    }
    p = (size_t)(end - buf) + 1;
    if (length - p < 32) goto done;
    size_t size = 0;
    unsigned char *source = read_blob(name, &size);
    int match = source && sha256(source, size, hash) && !memcmp(buf + p, hash, 32);
    free(source);
    if (!match) goto done;
    p += 32;
  }
  if (!files || p + 1 >= length) goto done;
  ++p;
  FILE *out = lp_fopen(ir, "w+b");
  if (!out) goto done;
  ok = fwrite(buf + p, 1, length - p, out) == length - p;
  if (ok) capture_header(out);
  if (fclose(out) || !*first_line) ok = 0;
done:
  free(buf);
  return ok;
}

static void save_graph(const char *path, const char *ir, const char *inputs, const char *stage) {
  FILE *in = lp_fopen(inputs, "rb");
  if (!in) return;
  unsigned files;
  size_t size = 0, key = strlen(path) + 1, prefix = strlen(stage);
  unsigned char *buf = NULL, *src = NULL, *code = NULL;
  if (fscanf(in, "%5u", &files) != 1 || fgetc(in) != '\n' || !files || files > 16384) goto done;
  code = read_blob(ir, &size);
  if (!code || !size) goto done;
  buf = malloc(32 + key + files * (1 + 1025 + 32) + 1 + size);
  if (!buf) goto done;
  memcpy(buf + 32, path, key);
  size_t p = 32 + key;
  for (unsigned i = 0; i < files; ++i) {
    unsigned len, bytes;
    char file[1025];
    if (fscanf(in, "%4u %8u", &len, &bytes) != 2 || fgetc(in) != '\n'
        || !len || len > 1024 || bytes > 67108864 || fread(file, 1, len, in) != len)
      goto done;
    file[len] = 0;
    size_t skip = prefix && !strncmp(file, stage, prefix) ? prefix : 0;
    buf[p++] = skip ? 'S' : 'F';
    memcpy(buf + p, file + skip, len + 1 - skip);
    p += len + 1 - skip;
    src = malloc(bytes ? bytes : 1);
    if (!src || fread(src, 1, bytes, in) != bytes || !sha256(src, bytes, buf + p)) goto done;
    free(src);
    src = NULL;
    p += 32;
  }
  if (fgetc(in) != EOF || ferror(in)) goto done;
  buf[p++] = 0;
  if (p + size > 256 * 1024 * 1024) goto done;
  memcpy(buf + p, code, size);
  free(code);
  code = NULL;
  p += size;
  if (!sha256(buf + 32, p - 32, buf)) goto done;
  fclose(in);
  in = NULL;
  FILE *out = lp_fopen(inputs, "wb");
  if (out) {
    int ok = fwrite(buf, 1, p, out) == p;
    if (!fclose(out) && ok) {
      larhost_mkdir(".lar-cache");
      larhost_rename(inputs, path);
    }
  }
done:
  if (in) fclose(in);
  free(buf);
  free(src);
  free(code);
}

int64_t larhost_incremental(const char *ir, const char *inputs) {
  char path[96], stage[64] = "";
  if (count < 2) return -1;
  snprintf(stage, sizeof stage, ".larc-src-%lld/", (long long)larhost_pid());
  size_t prefix = strlen(stage);
  if (strncmp(argv_buf[1], stage, prefix) || strcmp(argv_buf[1] + prefix, ".entry.larp"))
    stage[0] = 0;
  if (!cache_key(argv_buf[0], path, *stage ? "ir-pkg" : "ir", strlen(stage)))
    return larhost_exec(2, ir) ? -1 : 0;
  if (restore_graph(path, ir, stage)) {
    while (count) free((void *)argv_buf[--count]);
    return 1;
  }
  larhost_arg(0, "--snapshot");
  larhost_arg(0, inputs);
  int status = larhost_exec(2, ir);
  if (!status) save_graph(path, ir, inputs, stage);
  larhost_remove(inputs);
  return status ? -1 : 0;
}

// The checksum and payload share an atomic rename, including when two
// builds finish concurrently. A truncated entry falls back to compilation.
static int transfer_object(const char *from, const char *to, const char *key, int save) {
  size_t size = 0;
  unsigned char *buf = read_blob(from, &size), hash[32], identity[32 + 96] = {0};
  size_t skip = save ? 0 : 32;
  // Bind the checksum to both the expected compiler input and the payload.
  // Copying a valid object from another entry must also cause a miss.
  memcpy(identity + 32, key, strlen(key));
  int ok = size > skip && sha256(buf + skip, size - skip, identity)
      && sha256(identity, sizeof identity, hash)
      && (save || !memcmp(buf, hash, 32));
  FILE *out = ok ? lp_fopen(to, "wb") : NULL;
  if (!out) {
    free(buf);
    return 0;
  }
  ok = (!save || fwrite(hash, 1, 32, out) == 32)
    && fwrite(buf + skip, 1, size - skip, out) == size - skip;
  if (fclose(out)) ok = 0;
  free(buf);
  return ok;
}

int64_t larhost_object(const char *ir, const char *obj) {
  char path[96];
  int cacheable = cache_key(ir, path, "obj", 0);
  if (cacheable && transfer_object(path, obj, path, 0)) {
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
      if (!transfer_object(obj, tmp, path, 1) || larhost_rename(tmp, path))
        larhost_remove(tmp);
    }
  }
  return 0;
}
