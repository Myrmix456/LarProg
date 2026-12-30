#include <ctype.h>
#include <errno.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
void lp_show(int64_t x) { printf("%" PRId64 "\n", x); }
void lp_show_unsigned(uint64_t x) { printf("%" PRIu64 "\n", x); }
void lp_show_f32(float x) { printf("%.9g\n", (double)x); }
void lp_show_f64(double x) { printf("%.17g\n", x); }
void lp_show_char(uint32_t x) {
  if (x > 0x10ffff || (x >= 0xd800 && x <= 0xdfff))
    x = 0xfffd;
  char out[5];
  unsigned n = x < 128 ? 1 : x < 2048 ? 2 : x < 65536 ? 3 : 4;
  out[n] = '\n';
  for (unsigned i = n - 1; i > 0; --i) {
    out[i] = (char)(128 | (x & 63));
    x >>= 6;
  }
  out[0] = (char)(x | (n == 1 ? 0 : n == 2 ? 192 : n == 3 ? 224 : 240));
  fwrite(out, 1, n + 1, stdout);
}
void lp_line(const char *s) { puts(s); }
int64_t larstd_error_line(const char *s) {
  return fputs(s, stderr) < 0 || fputc('\n', stderr) == EOF ? -1 : 0;
}
int64_t lp_read(void) {
  char line[128];
  size_t n = 0;
  int c;
  while ((c = getchar()) != '\n' && c != EOF) {
    if (!c || n == sizeof(line) - 1)
      goto bad;
    line[n++] = (char)c;
  }
  line[n] = 0;
  char *end;
  errno = 0;
  intmax_t v = strtoimax(line, &end, 10);
  if (end == line || errno || v < INT64_MIN || v > INT64_MAX)
    goto bad;
  while (isspace((unsigned char)*end))
    end++;
  if (!*end)
    return (int64_t)v;
bad:
  fputs("LP: expected i64 input\n", stderr);
  exit(2);
}
