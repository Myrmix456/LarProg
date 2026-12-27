#include "lp.h"
void fold(void) {
  for (int i = 1; i < length; i++) {
    Inst *s = &ir[i];
    if (s->op != '+' && s->op != '-' && s->op != '*' && s->op != NEG)
      continue;
    if (ir[s->x].op != NUM || (s->y && ir[s->y].op != NUM))
      continue;
    uint64_t a = (uint64_t)ir[s->x].num, b = (uint64_t)ir[s->y].num;
    uint64_t r = s->op == '+'   ? a + b
                 : s->op == '-' ? a - b
                 : s->op == '*' ? a * b
                                : 0 - a;
    memcpy(&s->num, &r, sizeof r);
    s->op = NUM;
  }
}
