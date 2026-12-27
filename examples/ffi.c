#include <stdint.h>
#include <string.h>

extern int64_t twice(int n);
void adjust(int64_t *value, int64_t delta) { *value += delta; }
int measure(const char *label) { return (int)strlen(label); }
int64_t callback(int n) { return twice(n); }
