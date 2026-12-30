// Blocking binary-mode files. A claim excludes concurrent operations,
// including close, without holding the registry lock across filesystem I/O.
#include "locks.h"
#include "aio.h"
#include "../compiler/include/utf8.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

const char *lp_concat(const char *, const char *);

typedef struct {
  int64_t id;
  FILE *file;
  int writing, busy;
} Stream;

static Stream streams[CAPACITY];
enum { LINE_MAX_BYTES = 1024 * 1024 };

FILE *lp_open_file(const char *path, int64_t mode) {
#ifdef _WIN32
  int count = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, path, -1, NULL, 0);
  if (!count)
    return NULL;
  wchar_t *wide = malloc((size_t)count * sizeof *wide);
  if (!wide)
    return NULL;
  FILE *file = NULL;
  if (MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, path, -1, wide, count))
    file = _wfopen(wide, mode == 0 ? L"rb" : mode == 1 ? L"wb" : L"ab");
  free(wide);
  return file;
#else
  return fopen(path, mode == 0 ? "rb" : mode == 1 ? "wb" : "ab");
#endif
}

int64_t larstd_stream_open(const char *path, int64_t mode) {
  if (!*path || mode < 0 || mode > 2)
    return 0;
  // Reserve before opening to avoid truncation on registry exhaustion.
  Stream *slot = NULL;
  enter();
  for (int i = 0; i < CAPACITY; ++i) {
    if (streams[i].id)
      continue;
    int64_t id = next_id();
    if (id) {
      slot = &streams[i];
      *slot = (Stream){id, NULL, mode != 0, 1};
    }
    break;
  }
  leave();
  if (!slot)
    return 0;
  FILE *file = lp_open_file(path, mode);
  enter();
  if (!file)
    slot->id = 0;
  slot->file = file;
  slot->busy = 0;
  int64_t id = slot->id;
  leave();
  return id;
}

static Stream *claim(int64_t id, int writing) {
  if (id <= 0)
    return NULL;
  Stream *found = NULL;
  enter();
  for (int i = 0; i < CAPACITY; ++i) {
    Stream *slot = &streams[i];
    if (slot->id == id && !slot->busy &&
        (writing < 0 || slot->writing == writing)) {
      slot->busy = 1;
      found = slot;
      break;
    }
  }
  leave();
  return found;
}

static void release(Stream *slot) {
  enter();
  slot->busy = 0;
  leave();
}

int64_t larstd_stream_close(int64_t id) {
  Stream *slot = claim(id, -1);
  if (!slot)
    return 0;
  int ok = fclose(slot->file) == 0;
  enter();
  *slot = (Stream){0};
  leave();
  return ok;
}

int64_t larstd_stream_flush(int64_t id) {
  Stream *slot = claim(id, 1);
  if (!slot)
    return 0;
  int ok = fflush(slot->file) == 0;
  release(slot);
  return ok;
}

int64_t larstd_stream_write(int64_t id, const char *data) {
  Stream *slot = claim(id, 1);
  if (!slot)
    return -1;
  size_t n = strlen(data);
  int ok = fwrite(data, 1, n, slot->file) == n && !ferror(slot->file);
  release(slot);
  return ok ? (int64_t)n : -1;
}

int64_t larstd_stream_put(int64_t id, int64_t byte_value) {
  if (byte_value < 0 || byte_value > 255)
    return 0;
  Stream *slot = claim(id, 1);
  if (!slot)
    return 0;
  int ok = fputc((int)byte_value, slot->file) != EOF;
  release(slot);
  return ok;
}

int64_t larstd_stream_get(int64_t id) {
  Stream *slot = claim(id, 0);
  if (!slot)
    return -2;
  int value = fgetc(slot->file);
  if (value == EOF)
    value = ferror(slot->file) ? -2 : -1;
  release(slot);
  return value;
}

const char *lp_stream_line(int64_t id, int64_t *status) {
  *status = -1;
  Stream *slot = claim(id, 0);
  if (!slot)
    return "";
  size_t used = 0, capacity = 256;
  char *data = malloc(capacity + 1);
  if (!data) {
    release(slot);
    return "";
  }
  int c, error = 0;
  while ((c = fgetc(slot->file)) != EOF && c != '\n') {
    if (error)
      continue; // Drain the rejected line through the next separator.
    if (!c)
      error = -2;
    else if (used == LINE_MAX_BYTES)
      error = -3;
    else {
      if (used == capacity) {
        capacity *= 2;
        char *larger = realloc(data, capacity + 1);
        if (!larger) {
          error = -1;
          continue;
        }
        data = larger;
      }
      data[used++] = (char)c;
    }
  }
  if (ferror(slot->file))
    error = -1;
  release(slot);
  if (!error && c == EOF && !used)
    error = 1;
  if (c == '\n' && used && data[used - 1] == '\r')
    --used;
  data[used] = 0;
  const char *p = data;
  while (!error && *p)
    if (decode_utf8(&p) < 0)
      error = -2;
  const char *line = error ? "" : lp_concat(data, "");
  free(data);
  *status = error;
  return line;
}
