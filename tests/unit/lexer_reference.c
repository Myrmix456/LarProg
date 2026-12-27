#include "lp.h"

// Serialize the actual Stage 0 scanner output without parsing or importing.
int main(int argc, char **argv) {
  if (argc != 2)
    return 2;
  FILE *f = fopen(argv[1], "rb");
  if (!f)
    return 2;
  size_t size = fread(source, 1, sizeof source, f);
  int failed = ferror(f);
  if (fclose(f) || failed)
    return 2;
  scan(argv[1], size);
  for (int i = 0; i <= LIMIT; i++) {
    Token t = tokens[i];
    printf("%d\n%d\n%d\n", t.k, t.pos, t.len);
    if (t.k == STR) {
      const unsigned char *s = (const unsigned char *)strings + t.pos + 1;
      while (*s)
        printf("%u\n", (unsigned)*s++);
      puts("0");
    }
    if (t.k == END)
      return 0;
  }
  return 2;
}
