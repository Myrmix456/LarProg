#include "lp.h"

// All constant values reduce to scalars. Text values hold an offset in strings.
static Node *table[LIMIT];
static int total, globals;
static size_t cursor;
void reset_constants(void) {
  total = globals = 0;
  cursor = sizeof source;
}
int const_scope(void) { return total; }
void end_constants(int saved) { total = saved; }
Node *constant(Token t) {
  for (int i = total - 1; i >= 0; i--)
    if (same_global(t, table[i]->t))
      return table[i];
  return NULL;
}
int64_t integer_value(Token t) {
  int64_t v = 0;
  for (int i = 0; i < t.len; i++) {
    int d = source[t.pos + i] - '0';
    if (v > (INT64_MAX - d) / 10)
      FAIL(t, 305, "integer out of range", "use a smaller literal");
    v = v * 10 + d;
  }
  return v;
}
static void resolve(Node *d, int depth) {
  if (d->life == 2)
    return;
  if (d->life == 1)
    FAIL(d->t, 370, "cyclic constant", "remove the circular reference");
  d->life = 1;
  evaluate(d->a, depth + 1);
  if (d->type)
    expect(d->a, d->type);
  d->type = d->a->type;
  d->value = d->a->value;
  d->life = 2;
}
void add_constant(Node *n, bool global) {
  if (constant(n->t) || builtin(n->t))
    FAIL(n->t, 371, "duplicate or reserved constant", "choose a unique name");
  table[total++] = n;
  if (global)
    globals = total;
  else
    resolve(n, 0);
}
void resolve_constants(void) {
  for (int i = 0; i < globals; i++)
    resolve(table[i], 0);
}
static bool name_is(Token t, const char *s) {
  return t.k == ID && strlen(s) == (size_t)t.len &&
         !memcmp(source + t.pos, s, t.len);
}
void evaluate(Node *n, int depth) {
  if (depth > 192)
    FAIL(n->t, 372, "constant expression too deep", "simplify the expression");
  int k = n->op;
  if (k == NUM) {
    n->type = I64;
    n->value = integer_value(n->t);
    return;
  }
  if (k == STR) {
    n->type = LP_TEXT;
    n->value = n->t.pos + 1;
    return;
  }
  if (k == TRUE_L || k == FALSE_L) {
    n->type = LP_BOOL;
    n->value = k == TRUE_L;
    return;
  }
  if (k == ID) {
    Node *d = constant(n->t);
    if (!d)
      FAIL(n->t, 373, "not a compile-time constant",
           "use a literal or const name");
    resolve(d, depth + 1);
    n->type = d->type;
    n->value = d->value;
    return;
  }
  if (k == CALL && (name_is(n->t, "len") || name_is(n->t, "bytes")) && n->a &&
      !n->a->next) {
    evaluate(n->a, depth + 1);
    expect(n->a, LP_TEXT);
    const unsigned char *p = (const unsigned char *)strings + n->a->value;
    n->type = I64;
    n->value = 0;
    bool bytes = name_is(n->t, "bytes");
    while (*p) {
      if (bytes || (*p & 192) != 128)
        n->value++;
      p++;
    }
    return;
  }
  if (k == NEG || k == '!') {
    evaluate(n->a, depth + 1);
    n->type = k == NEG ? I64 : LP_BOOL;
    expect(n->a, n->type);
    uint64_t bits =
        k == NEG ? 0 - (uint64_t)n->a->value : (uint64_t)!n->a->value;
    memcpy(&n->value, &bits, sizeof bits);
    return;
  }
  if (!(k == '+' || k == '-' || k == '*' || k == '/' || k == '%' || k == '<' ||
        k == '>' || (k >= EQ && k <= GE)))
    FAIL(n->t, 374, "operation unavailable at compile time",
         "use scalar arithmetic, comparisons, len or bytes");
  evaluate(n->a, depth + 1);
  evaluate(n->b, depth + 1);
  binary(n);
  int64_t a = n->a->value, b = n->b->value;
  if (n->op == CONCAT) {
    size_t x = strlen(strings + a), y = strlen(strings + b);
    if (x + y + 1 > sizeof strings - cursor)
      FAIL(n->t, 375, "constant text limit", "reduce concatenation");
    memcpy(strings + cursor, strings + a, x);
    memcpy(strings + cursor + x, strings + b, y + 1);
    n->value = (int64_t)cursor;
    cursor += x + y + 1;
    return;
  }
  if (n->op == TEXT_EQ || n->op == TEXT_NE) {
    n->value = (strcmp(strings + a, strings + b) == 0) == (k == EQ);
    return;
  }
  if (k == '/' || k == '%') {
    if (!b || (a == INT64_MIN && b == -1))
      FAIL(n->t, 376, "invalid constant division",
           "check divisor and signed overflow");
    n->value = k == '/' ? a / b : a % b;
    return;
  }
  if (n->type == LP_BOOL) {
    n->value = k == EQ    ? a == b
               : k == NE  ? a != b
               : k == '<' ? a < b
               : k == '>' ? a > b
               : k == LE  ? a <= b
                          : a >= b;
    return;
  }
  uint64_t x = (uint64_t)a, y = (uint64_t)b,
           r = k == '+'   ? x + y
               : k == '-' ? x - y
                          : x * y;
  memcpy(&n->value, &r, sizeof r);
}
