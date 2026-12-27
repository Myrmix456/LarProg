#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

int64_t larstd_write(const char *path, const char *data, int64_t append_mode) {
  FILE *file = fopen(path, append_mode ? "ab" : "wb");
  if (!file)
    return -1;
  size_t n = strlen(data);
  size_t written = fwrite(data, 1, n, file);
  return fclose(file) == 0 && written == n ? (int64_t)n : -1;
}
int64_t larstd_size(const char *path) {
  FILE *file = fopen(path, "rb");
  if (!file)
    return -1;
#ifdef _WIN32
  int64_t n = _fseeki64(file, 0, SEEK_END) == 0 ? _ftelli64(file) : -1;
#else
  int64_t n = fseek(file, 0, SEEK_END) == 0 ? ftell(file) : -1;
#endif
  return fclose(file) == 0 ? n : -1;
}
int64_t larstd_has_env(const char *name) { return getenv(name) != NULL; }
int64_t larstd_now(void) { return (int64_t)time(NULL); }
