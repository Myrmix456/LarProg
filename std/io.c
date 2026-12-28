#include <ctype.h>
#include <errno.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
void lp_show(int64_t x) { printf("%" PRId64 "\n", x); }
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
