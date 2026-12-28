#include "lp.h"
char source[1048577];
const char *files[MODULE_LIMIT];
int starts[MODULE_LIMIT], file_count;
void print_diagnostic(Token t, int code, const char *why, const char *hint) {
  int unit = file_count - 1;
  while (unit > 0 && starts[unit] > t.pos)
    unit--;
  const char *filename = files[unit];
  int start = starts[unit], line = 1, end = t.pos;
  for (int i = start; i < t.pos; i++)
    if (source[i] == '\n') {
      line++;
      start = i + 1;
    }
  while (source[end] && source[end] != '\n' && source[end] != '\r')
    end++;
  fprintf(stderr, "%s:%d:%d: E%03d %s\n%.*s\n", filename, line,
          t.pos - start + 1, code, why, end - start, source + start);
  for (int i = start; i < t.pos; i++)
    fputc(source[i] == '\t' ? '\t' : ' ', stderr);
  fprintf(stderr, "^\nhint: %s\n", hint);
}

void diagnostic(Token t, int code, const char *why, const char *hint) {
  print_diagnostic(t, code, why, hint);
  exit(1);
}
