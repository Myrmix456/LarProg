#include "../compiler/include/utf8.h"
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

// A mark denotes the head before a region. Returned text stays in the caller's
// region.
typedef struct Block {
  struct Block *prev;
  char data[];
} Block;
static _Thread_local Block *head;
// Only retain immutable region data whose lifetime we can observe. Pointers
// from arguments, literals and foreign code never enter this cache.
typedef struct {
  const char *text, *cursor;
  int64_t chars, next;
  int ascii;
} TextIndex;
static _Thread_local TextIndex recent;
static _Thread_local int registered;
// Worker threads release their own region on return instead of at process exit.
void lp_worker_begin(void) { registered = 1; }
// Pool tasks sharing an OS thread must never inherit mutex ownership.
static _Thread_local int64_t task_id;
int64_t lp_task_id(void) { return task_id; }
void lp_set_task_id(int64_t id) { task_id = id; }
void *lp_mark(void) { return head; }
void lp_reset(void *mark) {
  while (head != mark) {
    Block *p = head;
    if (recent.text == p->data)
      recent = (TextIndex){0};
    head = p->prev;
    free(p);
  }
}
static void finish(void) { lp_reset(NULL); }
static void fail(const char *msg) {
  fprintf(stderr, "LP: %s\n", msg);
  exit(2);
}
static char *reserve_text(size_t n) {
  if (n > SIZE_MAX - sizeof(Block) - 1)
    fail("text too large");
  if (!registered && atexit(finish))
    fail("cannot register text cleanup");
  registered = 1;
  Block *p = malloc(sizeof(Block) + n + 1);
  if (!p)
    fail("out of memory");
  p->prev = head;
  head = p;
  p->data[n] = 0;
  return p->data;
}
// Environment records and shared variable cells use the same region as
// returned text. The block header leaves data pointer-aligned.
void *lp_env(int64_t bytes) {
  if (bytes < 0)
    fail("invalid closure size");
  return reserve_text((size_t)bytes);
}
static int valid_text(const char *p) {
  while (*p)
    if (decode_utf8(&p) < 0)
      return 0;
  return 1;
}

static int arg_count;
static char **arguments;
void lp_set_args(int argc, char **argv) {
  arg_count = argc > 0 ? argc - 1 : 0;
  arguments = argv;
}
int64_t larstd_arg_count(void) { return arg_count; }
const char *lp_arg(int64_t index, int64_t *status) {
  *status = 1;
  if (index < 0 || index >= arg_count)
    return "";
  const char *value = arguments[index + 1];
  if (!valid_text(value)) {
    *status = 2;
    return "";
  }
  *status = 0;
  return value;
}

const char *lp_read_text(const char *path, int64_t *status) {
  *status = 1;
  FILE *file = fopen(path, "rb");
  if (!file)
    return "";
  size_t n = 0, cap = 4096;
  char *buf = malloc(cap + 1);
  while (buf) {
    n += fread(buf + n, 1, cap - n, file);
    if (n < cap)
      break;
    char *next = cap <= (SIZE_MAX - 1) / 2 ? realloc(buf, cap * 2 + 1) : NULL;
    if (!next) {
      free(buf);
      buf = NULL;
      break;
    }
    buf = next;
    cap *= 2;
  }
  int ok = buf && feof(file) && !ferror(file);
  if (fclose(file) || !ok) {
    free(buf);
    return "";
  }
  buf[n] = 0;
  // Keep the valid prefix on encoding failure. Its byte length locates the
  // offending byte without exposing malformed data to LarProg text values.
  const char *cursor = buf;
  *status = 0;
  while (cursor < buf + n) {
    if (!*cursor || decode_utf8(&cursor) < 0) {
      *status = *cursor ? 2 : 3;
      n = (size_t)(cursor - buf);
      break;
    }
  }
  char *result = reserve_text(n);
  memcpy(result, buf, n);
  free(buf);
  return result;
}

const char *lp_rune(int64_t code, int64_t *status) {
  if (code <= 0 || code > 0x10ffff || (code >= 0xd800 && code <= 0xdfff)) {
    *status = 1;
    return "";
  }
  *status = 0;
  unsigned n = code < 128 ? 1 : code < 2048 ? 2 : code < 65536 ? 3 : 4;
  char *out = reserve_text(n);
  for (unsigned i = n - 1; i > 0; --i) {
    out[i] = (char)(128 | (code & 63));
    code >>= 6;
  }
  out[0] = (char)(code | (n == 1 ? 0 : n == 2 ? 192 : n == 3 ? 224 : 240));
  return out;
}

int64_t lp_chars(const char *p) {
  if (recent.text == p)
    return recent.chars;
  const char *start = p;
  int64_t n = 0;
  while (*p) {
    if (decode_utf8(&p) < 0)
      fail("invalid UTF-8");
    n++;
  }
  if (head && head->data == start)
    recent = (TextIndex){start, start, n, 0, p - start == n};
  return n;
}
int64_t lp_bytes(const char *s) { return (int64_t)strlen(s); }
int64_t lp_equal(const char *a, const char *b) { return strcmp(a, b) == 0; }
const char *lp_concat(const char *a, const char *b) {
  size_t x = strlen(a), y = strlen(b);
  if (x > SIZE_MAX - y)
    fail("text too large");
  char *r = reserve_text(x + y);
  memcpy(r, a, x);
  memcpy(r + x, b, y);
  return r;
}
static const char *seek_char(const char *s, int64_t index) {
  if (index < 0)
    fail("text index out of bounds");
  while (index--) {
    if (!*s || decode_utf8(&s) < 0)
      fail("text index out of bounds");
  }
  return s;
}
int64_t lp_code(const char *s, int64_t index) {
  if (recent.text == s) {
    if ((uint64_t)index >= (uint64_t)recent.chars)
      fail("text index out of bounds");
    if (recent.ascii)
      return (unsigned char)s[index];
    const char *at = index >= recent.next
                         ? seek_char(recent.cursor, index - recent.next)
                         : seek_char(s, index);
    int code = decode_utf8(&at);
    recent.cursor = at;
    recent.next = index + 1;
    return code;
  }
  s = seek_char(s, index);
  if (!*s)
    fail("text index out of bounds");
  return decode_utf8(&s);
}
const char *lp_sub(const char *s, int64_t lo, int64_t hi) {
  if (lo > hi)
    fail("text range out of bounds");
  const char *start = seek_char(s, lo);
  const char *end = seek_char(start, hi - lo);
  size_t n = (size_t)(end - start);
  char *r = reserve_text(n);
  memcpy(r, start, n);
  return r;
}
const char *lp_input(void) {
  size_t n = 0, cap = 128;
  char *line = malloc(cap);
  if (!line)
    fail("out of memory");
  int c;
  while ((c = getchar()) != '\n' && c != EOF) {
    if (!c || n >= 1048576) {
      free(line);
      fail("invalid text input");
    }
    if (n + 1 == cap) {
      cap *= 2;
      char *tmp = realloc(line, cap);
      if (!tmp) {
        free(line);
        fail("out of memory");
      }
      line = tmp;
    }
    line[n++] = (char)c;
  }
  if (n && line[n - 1] == '\r')
    n--;
  char *r = reserve_text(n);
  memcpy(r, line, n);
  free(line);
  lp_chars(r);
  return r;
}
