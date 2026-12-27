#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
void lp_range(int64_t start, int64_t end, int64_t size) {
  if (start < 0 || start > end || end > size) {
    fputs("LP: slice out of bounds\n", stderr);
    exit(2);
  }
}
void lp_bounds(int64_t index, int64_t size) {
  if (index < 0 || index >= size) {
    fputs("LP: index out of bounds\n", stderr);
    exit(2);
  }
}
void lp_fault(void) {
  fputs("LP: invalid division\n", stderr);
  exit(2);
}
